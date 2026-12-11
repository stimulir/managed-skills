"""Resolve reviewed local images into inspected native request slots."""
import copy
import json
import re
import shutil
import subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import urlsplit


def bindings(call):
    if call.get('provider','treg')!='treg':
        import importlib.util
        spec=importlib.util.spec_from_file_location('delivery_native',Path(__file__).with_name('native.py'));native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)
        return native.bindings(call)
    rows=call.get('reference_bindings',[])
    if not isinstance(rows,list) or len(rows)>20:raise ValueError('Use at most 20 reference bindings')
    schema=call['catalog'].get('endpoint',call['catalog']).get('input',{}).get('body',{})
    occupied=set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('reference_id'),str):raise ValueError('Reference ID required')
        path=r.get('body_path','');index=r.get('index')
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*(\.[A-Za-z_][A-Za-z_0-9]*)*',path):raise ValueError('Invalid native image field path')
        node=call['body'];props=schema;spec={}
        for key in path.split('.'):
            spec=props.get(key,{})
            if not isinstance(node,dict) or key not in node:raise ValueError('Native image slot is missing')
            node=node[key];props=spec.get('properties',{})
        if spec.get('type')!='array' or spec.get('items',{}).get('type')!='string':raise ValueError('Catalog must declare an image URL array')
        # Do not allow reference injection into an arbitrary string array.
        if not re.search(r'image|reference',path,re.I):raise ValueError('Bind only native image reference fields')
        if type(index)!=int or not isinstance(node,list) or not 0<=index<len(node):raise ValueError('Invalid reference array index')
        if node[index]!='studio-ref:'+r['reference_id']:raise ValueError('Reference slot must contain its exact studio-ref placeholder')
        slot=(path,index)
        if slot in occupied:raise ValueError('Duplicate reference slot')
        occupied.add(slot)
    placeholders=[]
    def visit(node,path=''):
        if isinstance(node,dict):
            for k,v in node.items():visit(v,path+'.'+k if path else k)
        elif isinstance(node,list):
            for i,v in enumerate(node):
                if isinstance(v,str) and v.startswith('studio-ref:'):placeholders.append((path,i))
                else:visit(v,path+'.'+str(i))
        elif isinstance(node,str) and 'studio-ref:' in node:raise ValueError('Reference placeholder outside a bound image array')
    visit(call['body'])
    if set(placeholders)!=occupied:raise ValueError('Every reference placeholder needs an explicit binding')
    return copy.deepcopy(rows)


def resolve(call,urls):
    body=copy.deepcopy(call['body'])
    for r in bindings(call):
        url=urls.get(r['reference_id'],'');u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Hosted public HTTPS image URL required')
        node=body
        for key in r['body_path'].split('.'):node=node[key]
        node[r['index']]=url
    return body


def host_image(path):
    command=shutil.which('treg')
    if not command:raise ValueError('Treg CLI required for approved reference upload')
    if Path(path).stat().st_size>30_000_000:raise ValueError('Reference exceeds Treg hosting size limit')
    result=subprocess.run([command,'--json','host',str(path)],capture_output=True,text=True,timeout=90)
    if result.returncode:raise ValueError('Reference hosting failed; verify the Treg connection')
    data=json.loads(result.stdout);url=data.get('url','');u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Host did not return an HTTPS image URL')
    # The upload token never enters project state, receipts, or prompts.
    return {'url':url,'expires_at':(datetime.now(timezone.utc)+timedelta(days=6)).isoformat()}
