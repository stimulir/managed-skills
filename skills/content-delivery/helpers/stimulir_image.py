"""Run with the installed Stimulir CLI interpreter. Never emit credentials or raw API errors."""
import base64
import hashlib
import json
import sys
from pathlib import Path
from stimulir_cli.inference_auth import inference_api_key
from stimulir import StimulirClient


def generate(reservation,root):
    body=json.loads(Path(reservation).read_text())['request']['body']
    with inference_api_key() as key:
        client=StimulirClient(api_key=key)
        rows=client.models.catalogue(purpose='inference',enabled_only=True)
        row=next((r for r in rows if r.get('id')==body['model']),None)
        if not row or not row.get('inference',{}).get('enabled'):raise ValueError('Model is not enabled in this workspace')
        result=client.images.generate(**body,n=1,response_format='b64_json')
    assets=[]
    for i,item in enumerate(result.get('data',[])):
        ext={'image/png':'.png','image/jpeg':'.jpg','image/webp':'.webp'}.get(item.get('mime_type'))
        raw=base64.b64decode(item['b64_json'],validate=True)
        if not ext or not raw or len(raw)>12*1024*1024:raise ValueError('Invalid generated image')
        path=Path(root)/('media-'+str(i)+ext);path.write_bytes(raw)
        assets.append({'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})
    if len(assets)!=1:raise ValueError('Expected one generated image')
    receipt={'provider':'stimulir','state':'complete','local_assets':assets,'model':body['model']}
    path=Path(root)/'result.json';temp=path.with_suffix('.tmp');temp.write_text(json.dumps(receipt));temp.replace(path)
    return receipt

if __name__=='__main__':
    try:print(json.dumps(generate(sys.argv[1],sys.argv[2])))
    except Exception:print('Stimulir image operation failed; preserve the reservation and inspect the provider.',file=sys.stderr);sys.exit(1)
