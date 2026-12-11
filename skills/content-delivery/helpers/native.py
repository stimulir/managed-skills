"""Native production adapters. No shell commands, credential persistence or automatic replay."""
import copy
import hashlib
import json
import shutil
import subprocess
import uuid
from pathlib import Path

PROVIDERS = ('treg', 'dreamina', 'stimulir')
IMAGE_FIELDS = {'model','prompt','size','quality','background','output_format','output_compression','moderation','aspect_ratio','image_size'}
DREAMINA_FIELDS = {'model','prompt','mode','ratio','resolution','duration','count','quality','background','references'}


def command(name):
    path=shutil.which(name)
    if not path and (Path.home()/'.local/bin'/name).is_file():path=str(Path.home()/'.local/bin'/name)
    if not path:raise ValueError(name+' is not installed')
    return path


def cli(args,timeout=90):
    result=subprocess.run([command('dreamina-canvas'),*args,'--non-interactive','--format','json'],capture_output=True,text=True,timeout=timeout)
    try:body=json.loads(result.stdout.strip() or result.stderr.strip())
    except (ValueError,TypeError):raise ValueError('Dreamina returned no JSON receipt; preserve the original operation')
    return result.returncode,body


def checked(args):
    code,body=cli(args)
    if code or not body.get('ok'):raise ValueError('Dreamina request failed (exit '+str(code)+', code '+str(body.get('error',{}).get('code'))+'); check authentication or canvas access')
    return body.get('data',{})


def validate(call):
    provider=call.get('provider')
    body=call.get('body')
    if provider not in PROVIDERS[1:] or not isinstance(body,dict):raise ValueError('Unsupported production provider or body')
    if len(str(body.get('prompt','')))>32000:raise ValueError('Generation prompt too long')
    if not all(isinstance(body.get(k),str) and body[k].strip() for k in ('model','prompt')):raise ValueError('Model and complete prompt required')
    if provider=='dreamina':
        if set(body)-DREAMINA_FIELDS:raise ValueError('Unsupported Dreamina generation field')
        if call.get('media_type') not in ('image','video'):raise ValueError('Dreamina adapter supports image and video')
        if body.get('mode') not in (('t2i','i2i') if call['media_type']=='image' else ('t2v','first_last_frame','m2v')):raise ValueError('Choose an inspected Dreamina mode')
        try:uuid.UUID(call['canvas_id'])
        except (KeyError,ValueError,TypeError):raise ValueError('Explicit Dreamina canvas UUID required')
        if type(call.get('max_credits'))!=int or call['max_credits']<0:raise ValueError('Approved Dreamina credit ceiling required')
        if body.get('count',1)!=1:raise ValueError('Use one output per take')
        refs=body.get('references',[])
        if not isinstance(refs,list) or any(not isinstance(r,str) or not r.startswith('studio-ref:') for r in refs):raise ValueError('Bind reviewed Studio images; no arbitrary remote reference IDs')
        if body['mode'] in ('t2i','t2v') and refs:raise ValueError('Choose a reference-capable mode')
        if body['mode'] in ('i2i','first_last_frame','m2v') and not refs:raise ValueError('Reference mode needs actual reviewed images')
    else:
        if set(body)-IMAGE_FIELDS:raise ValueError('Stimulir gateway currently supports text-to-image only; reference inputs need a verified deployed image adapter')
        model=body['model'].split('/',1)[-1]
        if not (model.startswith('gpt-image-') or model.startswith('gemini-') and 'image' in model):raise ValueError('Stimulir gateway does not currently serve FLUX; verify deployment before using image inputs')
        if call.get('reference_bindings'):raise ValueError('Stimulir image inputs are not supported by this gateway')
        if type(call.get('max_cost_micro_usd'))!=int or call['max_cost_micro_usd']<0:raise ValueError('Explicit estimated USD allowance required')
        if call.get('cost_enforcement')!='estimate_only':raise ValueError('Stimulir image gateway has no server spend ceiling; acknowledge estimate_only')


def bindings(call):
    validate(call)
    refs=call['body'].get('references',[])
    rows=call.get('reference_bindings',[])
    if not isinstance(rows,list) or len(rows)!=len(refs) or len(rows)>20:raise ValueError('Bind every native reference slot')
    slots=set()
    for r in rows:
        i=r.get('index');rid=r.get('reference_id')
        if r.get('body_path')!='references' or type(i)!=int or not 0<=i<len(refs) or i in slots or not isinstance(rid,str) or refs[i]!='studio-ref:'+rid:raise ValueError('Invalid native reference binding')
        slots.add(i)
    return copy.deepcopy(rows)


def asset(path):
    path=Path(path);raw=path.read_bytes()
    if not raw or len(raw)>250_000_000:raise ValueError('Invalid generated media size')
    return {'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}


def submit(call,root,lib,files):
    validate(call);root=Path(root);root.mkdir(parents=True,exist_ok=True)
    reservation=root/'submission.json'
    if reservation.exists():raise ValueError('Take already attempted; reconcile the original operation, never resubmit')
    provider=call['provider']
    result={'provider':provider,'state':'unknown','model':call['body']['model']}
    if provider=='dreamina':result.update(task_id=str(uuid.uuid4()),canvas_id=call['canvas_id'],media_type=call['media_type'],max_credits=call['max_credits'])
    # Reserve before uploads or generation. A process death cannot cause automatic paid replay.
    lib.atomic(reservation,{'request':call,'at':lib.now(),**result});lib.atomic(root/'result.json',result)
    try:
        if provider=='dreamina':
            refs=[]
            for r in sorted(bindings(call),key=lambda r:r['index']):
                source=files.get(r['reference_id'])
                if not source:raise ValueError('Reviewed local reference bytes required')
                resource_id=str(uuid.uuid4())
                data=checked(['resource','upload','--project-id',call['canvas_id'],'--resource-id',resource_id,'--file',str(source),'--type','image'])
                refs.append('res:'+data['resourceId'])
            args=['node','create',call['media_type'],'--project-id',call['canvas_id'],'--title',call['id'],'--submit-id',result['task_id'],'--run','--credit-ceiling',str(call['max_credits'])]
            for k,v in call['body'].items():
                if k!='references':args.extend(['--'+k,str(v)])
            for ref in refs:args.extend(['--ref',ref])
            code,receipt=cli(args,180)
            data=receipt.get('data',{});sub=data.get('submission',{});partial=(receipt.get('partialData',{}).get('items') or [{}])[0]
            result['node_id']=data.get('node',{}).get('nodeId') or partial.get('nodeId')
            result['request_id']=receipt.get('meta',{}).get('requestId')
            result['error_code']=receipt.get('error',{}).get('code')
            if sub.get('submitId') and sub['submitId']!=result['task_id']:raise ValueError('Submission identity mismatch; inspect original operation')
            result['state']='pending' if sub.get('state','').lower()=='accepted' else 'awaiting_confirmation' if code==10 else 'unknown'
            result['minimum_credits']=receipt.get('creditConfirmation',{}).get('minimumCreditCeiling')
        else:
            # Execute in the installed CLI's Python so its released auth and SDK are used.
            binary=Path(command('stimulir')).resolve()
            first=binary.open().readline().strip()
            python=first[2:] if first.startswith('#!/') and 'python' in first else None
            if not python or not Path(python).is_file():raise ValueError('Stimulir Python CLI installation required')
            proc=subprocess.run([python,str(Path(__file__).with_name('stimulir_image.py')),str(root/'submission.json'),str(root)],capture_output=True,text=True,timeout=660)
            if proc.returncode:raise ValueError('Stimulir image execution failed; inspect login, model availability and gateway status. Do not replay an uncertain generation.')
            result.update(json.loads(proc.stdout))
        lib.atomic(root/'result.json',result);return result
    except Exception:
        lib.atomic(root/'result.json',result);raise


def poll(take,root,lib):
    root=Path(root)
    saved_path=root/'result.json'
    if saved_path.exists():take={**take,**json.loads(saved_path.read_text())}
    if take.get('provider')=='stimulir':
        saved=json.loads((root/'result.json').read_text())
        return saved
    data=checked(['operation','status',take['task_id'],'--project-id',take['canvas_id']])
    rows=data.get('resources',[]);state=str(data.get('state','')).lower()
    result={k:take[k] for k in ('provider','task_id','canvas_id','media_type','model') if k in take}
    result['state']='failed' if state=='failed' or any(r.get('state')=='failed' for r in rows) else 'pending' if state in ('pending','running') else 'awaiting_confirmation' if state=='awaiting_confirmation' else 'unknown'
    result['resource_ids']=[r['resourceId'] for r in rows if r.get('resourceId')]
    if rows and state=='succeeded' and all(r.get('state')=='succeeded' for r in rows):
        local=[]
        for i,r in enumerate(rows):
            ext=str(r.get('format','')).lower().lstrip('.')
            if ext not in ('png','jpeg','jpg','webp','mp4','mov'):ext='mp4' if take['media_type']=='video' else 'png'
            path=root/('media-'+str(i)+'.'+ext)
            checked(['resource','download',r['resourceId'],'--project-id',take['canvas_id'],'--output',str(path)])
            local.append(asset(path))
        result.update(state='complete',local_assets=local)
    lib.atomic(root/'result.json',result);return result


def capabilities():
    result={'treg':{'status':'catalog','detail':'Inspect the live Treg catalog for each requested model.'},'stimulir':{'status':'installed' if shutil.which('stimulir') else 'missing','image_inputs':False,'detail':'Text images through the Stimulir SDK. FLUX reference images require a verified enabled deployment; not available through this gateway.'}}
    try:
        code,body=cli(['auth','status'],15)
        result['dreamina']={'status':'connected' if not code and body.get('data',{}).get('loggedIn') else 'login_required','detail':'Image and video with reviewed image references; Dreamina credits and explicit canvas.'}
    except Exception:result['dreamina']={'status':'missing','detail':'Install the official Dreamina Canvas CLI and sign in.'}
    return result
