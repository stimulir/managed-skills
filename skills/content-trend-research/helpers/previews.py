"""Durable image previews. No paid calls on reads; explicit bounded Treg refresh only."""
import hashlib,http.client,ipaddress,json,socket,ssl,threading,uuid
from pathlib import Path
from urllib.parse import urlsplit,urljoin
import importlib.util
_spec=importlib.util.spec_from_file_location("preview_library",Path(__file__).with_name("library.py"))
library=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(library)

LIMIT=5_000_000

def download(url):
    """Pin public DNS addresses for each HTTPS hop; never forward credentials."""
    for _ in range(4):
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):raise ValueError('Public HTTPS image required')
        addresses=socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Private image address rejected')
        conn=http.client.HTTPSConnection(u.hostname,timeout=15)
        raw=socket.create_connection((addresses[0][4][0],443),timeout=15)
        try:
            conn.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=u.hostname)
            conn.request('GET',u.path+('?' + u.query if u.query else ''),headers={'User-Agent':'ContentStudio/0.7','Accept':'image/*'})
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):
                url=urljoin(url,response.getheader('Location',''));continue
            if response.status!=200:raise ValueError('Image host returned HTTP '+str(response.status))
            if not response.getheader('Content-Type','').split(';')[0].startswith('image/'):raise ValueError('Response is not an image')
            content=response.read(LIMIT+1)
            if len(content)>LIMIT:raise ValueError('Image exceeds 5 MB')
            suffix=image_type(content)
            return content,suffix
        finally:conn.close();raw.close()
    raise ValueError('Too many image redirects')

def image_type(data):
    if data.startswith(b'\xff\xd8\xff'):return '.jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):return '.png'
    if data.startswith((b'GIF87a',b'GIF89a')):return '.gif'
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP':return '.webp'
    raise ValueError('Unsupported or invalid image bytes')

def image_candidates(data):
    """Read explicit post-media fields, never creator avatars or arbitrary URLs."""
    found=[]
    keys={'thumbnail','thumbnail_url','thumbnail_src','display_url','displayUrl','cover','originCover','origin_cover','dynamicCover','cover_url','image_versions2','image_versions','image','images','image_url','imageUrl','thumbnails','poster','poster_url'}
    excluded={'author','user','owner','creator','avatar','music','related','comments'}
    def urls(v):
        if isinstance(v,str) and v.startswith('https://'):found.append(v)
        elif isinstance(v,list):
            for x in v:urls(x)
        elif isinstance(v,dict):
            for k,x in v.items():
                if k in ('url','url_list','urlList','candidates','src') or k in keys:urls(x)
    def walk(v,depth=0):
        if depth>12:return
        if isinstance(v,dict):
            for k,x in v.items():
                if k in excluded:continue
                if k in keys:urls(x)
                elif isinstance(x,(dict,list)):walk(x,depth+1)
        elif isinstance(v,list):
            for x in v[:20]:walk(x,depth+1)
    walk(data)
    return list(dict.fromkeys(found))[:8]

class Cache:
    def __init__(self,root,fetch=download):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.path=self.root/'manifest.json'
        self.entries=json.loads(self.path.read_text()) if self.path.exists() else {};self.lock=threading.RLock();self.fetch=fetch
    def save(self):library.atomic(self.path,self.entries)
    def file(self,ident):
        entry=self.entries.get(ident,{ });name=entry.get('file','')
        if not name or Path(name).name!=name:return None
        p=self.root/name
        return p if p.is_file() and not p.is_symlink() else None
    def describe(self,post):
        with self.lock:
            e=dict(self.entries.get(post['id'],{}));e['status']='cached' if self.file(post['id']) else ('not_cached' if e.get('status')=='cached' else e.get('status','not_cached' if post.get('thumbnail') else 'missing'))
            return e
    def store(self,post,urls,receipt=None):
        error='No thumbnail returned'
        for url in urls:
            try:
                data,ext=self.fetch(url);name=hashlib.sha256(data).hexdigest()+ext
                with self.lock:
                    tmp=self.root/(uuid.uuid4().hex+'.tmp');tmp.write_bytes(data);tmp.replace(self.root/name)
                    self.entries[post['id']]={'status':'cached','file':name,'source_url':url,'cached_at':library.now(),'receipt':receipt};self.save()
                return True
            except Exception as exc:error=str(exc) if isinstance(exc,ValueError) else 'Image download failed ('+type(exc).__name__+')'
        with self.lock:
            old=self.entries.get(post['id'],{});self.entries[post['id']]=dict(old,status='unavailable',last_error=error,attempted_at=library.now());self.save()
        return False
    def cache_existing(self,posts):
        for p in posts:
            if not self.file(p['id']) and (p['id'] not in self.entries or self.entries[p['id']].get('status')=='cached'):self.store(p,[p['thumbnail']] if p.get('thumbnail') else [])
    def refresh(self,posts,run_dir,per_post_micro=50000,request_fn=library.treg,progress=None):
        if type(per_post_micro)!=int or per_post_micro<0:raise ValueError('Set a nonnegative per-post budget')
        root=Path(run_dir);root.mkdir(parents=True,exist_ok=True);results=[];cost=0
        for p in posts:
            ident=p['id'];record={'id':ident};results.append(record)
            if self.file(ident):record['status']='cached';continue
            if self.entries.get(ident,{}).get('status')=='reconcile':
                record.update(status='reconcile',error='Reconcile the previous Treg receipt before retrying');continue
            if self.store(p,[p['thumbnail']] if p.get('thumbnail') else []):record['status']='cached';continue
            platform=p['platform']
            if platform not in ('instagram','tiktok','x','youtube','linkedin','facebook') or p.get('distribution')=='paid' or ident.startswith('meta:'):
                record.update(status='unavailable',error='No supported organic Treg detail adapter; refresh the source provider');continue
            operation='video.detail' if platform in ('tiktok','youtube') else 'post.detail';endpoint='treg.'+platform+'.'+operation
            attempt=root/(hashlib.sha256(ident.encode()).hexdigest()+'.json')
            if attempt.exists():raise ValueError('Refresh already attempted; reconcile receipt before retrying')
            try:
                catalog,_=request_fn('/catalog/endpoints/'+endpoint,{})
                body={'url':p.get('original_url') or p['url']}
                request={'endpoint':endpoint,'method':'POST','capability':platform+'.'+operation,'body':body,'query':{}}
                library.verify_read_catalog(request,catalog)
                library.atomic(attempt,{'status':'reserved','post_id':ident,'request':request,'catalog':catalog,'ceiling_micro_usd':per_post_micro})
                data,headers=request_fn('/call/'+endpoint,{}, {'X-Treg-Route-Max-Cost':str(per_post_micro/1_000_000),'Idempotency-Key':library.digest([str(root),ident])},method='POST',body=body)
                safe={k:v for k,v in headers.items() if k.startswith('x-treg-') or k=='http_status'}
                library.atomic(attempt,{'post_id':ident,'request':request,'catalog':catalog,'data':data,'headers':safe,'retrieved_at':library.now()})
                charged=headers.get('x-treg-cost-micro')
                if charged is None or not str(charged).isdigit() or int(charged)>per_post_micro:raise ValueError('Uncertain cost receipt; reconcile before retrying')
                cost+=int(charged)
                if headers.get('http_status')=='202' or headers.get('x-treg-upstream-failed') or data.get('_treg',{}).get('incomplete'):raise ValueError('Incomplete provider response; inspect receipt')
                output=data.get('output',{})
                node=output.get('video',output) if isinstance(output,dict) else {}
                returned=node.get('shortcode') if platform=='instagram' else node.get('post_id') or node.get('aweme_id') or node.get('id')
                if returned is not None and str(returned)!=ident.split(':',1)[-1]:raise ValueError('Provider returned a different post; preview rejected')
                urls=image_candidates(output)
                if not urls:urls=image_candidates(data.get('raw',{}))
                record['status']='cached' if self.store(p,urls,str(attempt)) else 'unavailable'
            except Exception as exc:
                record.update(status='unavailable',error=str(exc))
                with self.lock:
                    self.entries[ident]=dict(self.entries.get(ident,{}),status='unavailable',last_error=str(exc),attempted_at=library.now());self.save()
                # An attempted paid call with uncertain outcome must not be silently retried.
                if attempt.exists() and ('data' not in json.loads(attempt.read_text()) or 'Uncertain cost' in str(exc)):
                    record['status']='reconcile'
                    with self.lock:
                        self.entries[ident].update(status='reconcile',receipt=str(attempt));self.save()
                    break
            if progress:progress(len(results),len(posts))
        result={'results':results,'cost_micro_usd':cost,'cached':sum(r['status']=='cached' for r in results),'requested':len(posts)}
        library.atomic(root/'result.json',result);return result

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('library');p.add_argument('--cache',required=True);p.add_argument('--refresh',action='store_true');p.add_argument('--run-dir');p.add_argument('--per-post-micro',type=int,default=50000);a=p.parse_args()
    posts=json.loads(Path(a.library).read_text())['posts'];cache=Cache(a.cache)
    if a.refresh:
        if not a.run_dir:p.error('--refresh requires a unique --run-dir')
        print(json.dumps(cache.refresh(posts,a.run_dir,a.per_post_micro)))
    else:cache.cache_existing(posts);print(json.dumps({'cached':sum(bool(cache.file(p['id'])) for p in posts),'references':len(posts)}))
