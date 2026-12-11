"""Durable Treg generation and Postiz delivery. Caller owns approvals and brand scope."""
import copy
import importlib.util
import hashlib
import http.client
import ipaddress
import json
import math
import re
import socket
import ssl
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urljoin


_spec=importlib.util.spec_from_file_location('delivery_references',Path(__file__).with_name('references.py'))
references=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(references)

_native_spec=importlib.util.spec_from_file_location('delivery_native',Path(__file__).with_name('native.py'))
native=importlib.util.module_from_spec(_native_spec);_native_spec.loader.exec_module(native)

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def field(value,path):
    for key in path.split('.') if path else []:
        if isinstance(value,dict):value=value.get(key)
        elif isinstance(value,list) and key.isdigit():value=value[int(key)] if int(key)<len(value) else None
        else:return None
    return value


def endpoint(catalog):return catalog.get('endpoint',catalog)


def contract(catalog):
    e=endpoint(catalog)
    return {k:e.get(k) for k in ('id','method','capability','input','async','cost')}


def validate_generation(plan):
    if not isinstance(plan,dict):raise ValueError('Generation plan required')
    calls=plan.get('calls')
    if not isinstance(calls,list) or not 1<=len(calls)<=30:raise ValueError('Plan 1–30 generation takes')
    if type(plan.get('budget_micro_usd'))!=int or plan['budget_micro_usd']<0:raise ValueError('Nonnegative generation budget required')
    total=0;credits=0;ids=set()
    for call in calls:
        if not isinstance(call,dict):raise ValueError('Invalid generation take')
        for k in ('id','shot_id'):
            if not isinstance(call.get(k),str) or not call[k] or len(call[k])>150:raise ValueError('Invalid '+k)
        if call['id'] in ids:raise ValueError('Duplicate take ID')
        ids.add(call['id'])
        if call.get('provider','treg')!='treg':
            reject_credentials(call);native.validate(call);references.bindings(call)
            if call['provider']=='dreamina':credits+=call['max_credits']
            else:total+=call['max_cost_micro_usd']
            continue
        e=endpoint(call.get('catalog',{}))
        if e.get('id')!=call['endpoint'] or e.get('method')!='POST' or not str(e.get('capability','')).startswith(('video-gen.','image-gen.','voice-gen.','music-gen.')):raise ValueError('Use an inspected media generation POST catalog')
        if not isinstance(call.get('body'),dict):raise ValueError('Native generation body required')
        reject_credentials(call['body'])
        references.bindings(call)
        if type(call.get('max_cost_micro_usd'))!=int or call['max_cost_micro_usd']<0:raise ValueError('Explicit take cost ceiling required')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',call['endpoint']):raise ValueError('Invalid catalog endpoint ID')
        quote=quote_micro(e,call['body'])
        if quote>call['max_cost_micro_usd']:raise ValueError('Inspected model price exceeds take ceiling')
        total+=call['max_cost_micro_usd']
        # Native catalog required fields; provider-specific nested validation remains upstream.
        schema=e.get('input',{}).get('body',{})
        for name,spec in schema.items():
            if isinstance(spec,dict) and spec.get('required') and name not in call['body']:raise ValueError('Missing generation field: '+name)
        if not e.get('async') and not call.get('result_path'):raise ValueError('Map the inspected synchronous result URL path')
    if credits and (type(plan.get('budget_credits'))!=int or credits>plan['budget_credits']):raise ValueError('Dreamina take ceilings exceed total credit budget')
    if total>plan['budget_micro_usd']:raise ValueError('Take ceilings exceed total budget')
    return copy.deepcopy(plan)


def quote_micro(e,body):
    cost=e.get('cost') or {}
    if cost.get('type')=='free':return 0
    for row in cost.get('table',[]):
        if all(field({'body':body},k)==v for k,v in row.get('when',{}).items()):
            multiplier=field({'body':body},row['times']) if row.get('times') else 1
            if type(multiplier) not in (int,float) or multiplier<0:raise ValueError('Supply priced generation dimensions explicitly')
            return math.ceil(float(row['value'])*multiplier*1e6)
    if cost.get('table'):raise ValueError('No matching bounded catalog price for these model settings')
    price=cost.get('usd')
    if type(price) not in (int,float) or not math.isfinite(price) or price<0:raise ValueError('No bounded catalog price; inspect provider pricing before execution')
    return math.ceil(price*1e6)


def reject_credentials(value):
    if isinstance(value,dict):
        for k,v in value.items():
            if any(x in k.lower() for x in ('token','secret','authorization','api_key','apikey')):raise ValueError('Credentials belong in the connection, not a plan')
            reject_credentials(v)
    elif isinstance(value,list):
        for v in value:reject_credentials(v)


def receipt(lib,path,data,headers):
    lib.atomic(path,{'data':data,'headers':{k:v for k,v in headers.items() if k.startswith('x-treg-') or k=='http_status'},'retrieved_at':lib.now()})


def submit_take(call,root,lib,reference_urls=None):
    if call.get('provider','treg')!='treg':return native.submit(call,root,lib,reference_urls or {})
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    reservation=root/'submission.json'
    if reservation.exists():raise ValueError('Take already submitted or uncertain; reconcile, never resubmit')
    current,_=lib.treg('/catalog/endpoints/'+call['endpoint'],{})
    if contract(current)!=contract(call['catalog']):raise ValueError('Generation catalog changed; reprice and approve the plan')
    body=references.resolve(call,reference_urls or {})
    lib.atomic(reservation,{'state':'submitting','request':call,'wire_body':body,'at':lib.now()})
    try:
        data,headers=lib.treg('/call/'+call['endpoint'],{}, {'X-Treg-Route-Max-Cost':str(call['max_cost_micro_usd']/1e6),'Idempotency-Key':digest([str(root),call])},method='POST',body=body)
        receipt(lib,root/'receipt.json',data,headers)
        e=endpoint(current);a=e.get('async');task_id=field(data,a['id_from']) if a else None
        result={'state':'pending' if task_id else 'complete' if not a else 'unknown','task_id':task_id,'receipt':str(root/'receipt.json'),'async':a,'call_id':headers.get('x-treg-call-id'),'charged_micro':headers.get('x-treg-cost-micro'),'reserved_micro':headers.get('x-treg-reserved-micro'),'data':data}
        if not a:result['urls']=media_urls(field(data,call['result_path']))
        lib.atomic(root/'result.json',result);return result
    except Exception:
        lib.atomic(root/'result.json',{'state':'unknown','message':'Submission outcome uncertain; inspect Treg call history before recovery'})
        raise


def media_urls(value):
    values=value if isinstance(value,list) else [value]
    return [x for x in values if isinstance(x,str) and x.startswith('https://')]


def poll_take(take,root,lib):
    if take.get("provider","treg")!="treg":return native.poll(take,root,lib)
    a=take.get('async');task=take.get('task_id')
    if not a or not task:raise ValueError('No known provider task to reconcile; inspect Treg history')
    poll=a['poll'];catalog,_=lib.treg('/catalog/endpoints/'+poll['endpoint'],{})
    if endpoint(catalog).get('method')!='GET':raise ValueError('Only read-only task polling is supported')
    data,headers=lib.treg('/call/'+poll['endpoint'],{poll['param']['name']:task})
    receipt(lib,Path(root)/'poll-receipt.json',data,headers)
    status=field(data,a['status']['path']);result=copy.deepcopy(take);result['data']=data
    result['state']='complete' if status in a['status']['success'] else 'failed' if status in a['status']['failure'] else 'pending'
    if result['state']=='complete':
        r=a.get('result',{})
        if r.get('path'):result['urls']=media_urls(field(data,r['path']))
        elif r.get('fetch'):result.update(state='needs_fetch',message='Result requires the catalogued fetch route; retain task ID')
    lib.atomic(Path(root)/'result.json',result);return result


def download_media(url,destination,max_bytes=250_000_000):
    """Public HTTPS, DNS pinned per hop; no credentials or private-network fetches."""
    for _ in range(4):
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):raise ValueError('Public HTTPS media required')
        addresses=socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Private media address rejected')
        conn=http.client.HTTPSConnection(u.hostname,timeout=40);raw=socket.create_connection((addresses[0][4][0],443),timeout=40)
        try:
            conn.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=u.hostname)
            conn.request('GET',u.path+('?' + u.query if u.query else ''),headers={'User-Agent':'ContentStudio/0.10'})
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):url=urljoin(url,response.getheader('Location',''));continue
            if response.status!=200:raise ValueError('Media host returned HTTP '+str(response.status))
            mime=response.getheader('Content-Type','').split(';')[0]
            extensions={'video/mp4':'.mp4','video/webm':'.webm','image/png':'.png','image/jpeg':'.jpg','image/webp':'.webp','audio/mpeg':'.mp3','audio/wav':'.wav','audio/x-wav':'.wav'}
            if mime not in extensions:raise ValueError('Unsupported media response')
            path=Path(str(destination)+extensions[mime]);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.part');size=0;h=hashlib.sha256()
            try:
                with tmp.open('wb') as f:
                    while chunk:=response.read(65536):
                        size+=len(chunk)
                        if size>max_bytes:raise ValueError('Generated media exceeds size limit')
                        f.write(chunk);h.update(chunk)
                if not size:raise ValueError('Empty media')
                tmp.replace(path)
            finally:tmp.unlink(missing_ok=True)
            return {'path':str(path),'sha256':h.hexdigest(),'bytes':size}
        finally:conn.close();raw.close()
    raise ValueError('Too many media redirects')


class Postiz:
    def __init__(self,lib):self.lib=lib
    def call(self,suffix,query=None,body=None):
        ident='postiz.postiz.'+suffix;catalog,_=self.lib.treg('/catalog/endpoints/'+ident,{})
        method='POST' if body is not None else 'GET'
        if endpoint(catalog).get('method')!=method:raise ValueError('Postiz catalog method changed')
        return self.lib.treg('/call/'+ident,query or {},method=method,body=body)
    def channels(self):return self.call('channels.list')[0]
    def settings(self,ident):return self.call('channel.settings',{'id':ident})[0]
    def queue(self,start,end):return self.call('posts.list',{'startDate':start,'endDate':end})
    def submit(self,body,root):
        if body.get('type')!='schedule' or len(body.get('posts',[]))!=1:raise ValueError('Schedule one destination per durable submission')
        root=Path(root);root.mkdir(parents=True,exist_ok=True);reserved=root/'submission.json'
        if reserved.exists():raise ValueError('Submission exists; reconcile remote queue before any further action')
        self.lib.atomic(reserved,{'state':'submitting','body':body,'at':self.lib.now()})
        data,headers=self.call('post.create',body=body);receipt(self.lib,root/'receipt.json',data,headers)
        return data
    def match(self,data,remote_id,channel_id,caption):
        # Public API returns a posts array; accept only explicit matching identifiers.
        rows=data.get('posts',[]) if isinstance(data,dict) else data if isinstance(data,list) else []
        matches=[]
        for r in rows:
            integration=r.get('integration',{});ident=integration.get('id') if isinstance(integration,dict) else integration
            if str(ident or r.get('integrationId',''))!=str(channel_id):continue
            if remote_id and str(r.get('id'))!=str(remote_id):continue
            if not remote_id and r.get('content')!=caption:continue
            matches.append(r)
        return matches
