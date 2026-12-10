import copy,importlib.util,json,pathlib,tempfile,unittest
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parents[1]/'skills/content-delivery/helpers/execution.py';spec=importlib.util.spec_from_file_location('delivery_execution',P);ex=importlib.util.module_from_spec(spec);spec.loader.exec_module(ex)

def catalog():return {'endpoint':{'id':'fixture.video-gen.create','method':'POST','capability':'video-gen.fixture.generate','input':{'body':{'prompt':{'required':True}}},'cost':{'type':'free'},'async':{'id_from':'id','poll':{'endpoint':'fixture.task.get','param':{'name':'id'}},'status':{'path':'status','success':['done'],'failure':['failed']},'result':{'path':'url'}}}}
def call():return {'id':'take1','shot_id':'shot1','endpoint':'fixture.video-gen.create','catalog':catalog(),'body':{'prompt':'Synthetic test'},'max_cost_micro_usd':0}
class Fake:
 def __init__(self):self.calls=[];self.fail=False
 def now(self):return '2026-12-10T10:00:00Z'
 def atomic(self,p,v):p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v))
 def treg(self,path,query,headers=None,**kw):
  self.calls.append((path,query,kw))
  if path.startswith('/catalog/'):
   return (catalog() if 'create' in path else {'endpoint':{'method':'GET'}}),{}
  if self.fail:raise TimeoutError('Fixture timeout')
  if path.endswith('create'):return {'id':'known-task'},{'http_status':'202','x-treg-cost-micro':'0'}
  return {'status':'done','url':'https://cdn.example.com/result.mp4'},{}
class DeliveryTests(unittest.TestCase):
 def test_plan_budget_and_native_contract(self):
  p={'budget_micro_usd':0,'calls':[call()]};self.assertEqual(ex.validate_generation(p),p)
  p['calls'][0]['catalog']['endpoint']['cost']={'usd':1}
  with self.assertRaises(ValueError):ex.validate_generation(p)
  p['calls'][0]['max_cost_micro_usd']=1000000
  with self.assertRaises(ValueError):ex.validate_generation(p)
 def test_generation_rejects_publishing_endpoint(self):
  c=call();c['catalog']['endpoint']['capability']='x.post.create'
  with self.assertRaises(ValueError):ex.validate_generation({'budget_micro_usd':0,'calls':[c]})
 def test_price_dimensions(self):
  e={'cost':{'table':[{'when':{'body.resolution':'small'},'times':'body.seconds','value':.15}]}}
  self.assertEqual(ex.quote_micro(e,{'resolution':'small','seconds':5}),750000)
  with self.assertRaises(ValueError):ex.quote_micro(e,{'resolution':'small'})
 def test_reservation_blocks_duplicate_even_after_timeout(self):
  lib=Fake();lib.fail=True
  with tempfile.TemporaryDirectory() as root:
   with self.assertRaises(TimeoutError):ex.submit_take(call(),root,lib)
   lib.fail=False
   with self.assertRaisesRegex(ValueError,'reconcile'):ex.submit_take(call(),root,lib)
   self.assertEqual(sum(p.startswith('/call/') for p,_,_ in lib.calls),1)
 def test_poll_known_task_without_resubmitting(self):
  lib=Fake()
  with tempfile.TemporaryDirectory() as root:
   t=ex.submit_take(call(),root,lib);self.assertEqual(t['state'],'pending')
   t=ex.poll_take(t,root,lib);self.assertEqual(t['state'],'complete');self.assertEqual(t['urls'],['https://cdn.example.com/result.mp4'])
   self.assertEqual(sum(p.endswith('create') and p.startswith('/call/') for p,_,_ in lib.calls),1)
 def test_catalog_drift_blocks_before_reservation(self):
  lib=Fake();c=call();c['catalog']['endpoint']['cost']={'usd':10}
  with tempfile.TemporaryDirectory() as root:
   with self.assertRaisesRegex(ValueError,'changed'):ex.submit_take(c,root,lib)
   self.assertFalse((pathlib.Path(root)/'submission.json').exists())
 def test_private_media_download_rejected(self):
  with patch.object(ex.socket,'getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
   with self.assertRaisesRegex(ValueError,'Private'):ex.download_media('https://cdn.example.com/x.mp4','/tmp/no-write')
 def test_postiz_matching_never_crosses_accounts(self):
  c=ex.Postiz(Fake());data={'posts':[{'id':'p','content':'same','integration':{'id':'other'}}]}
  self.assertEqual(c.match(data,'p','wanted','same'),[])
 def test_postiz_is_schedule_only_and_once(self):
  lib=Fake();client=ex.Postiz(lib)
  with tempfile.TemporaryDirectory() as root:
   with self.assertRaises(ValueError):client.submit({'type':'now','posts':[{}]},root)
   with patch.object(client,'call',return_value=([{'postId':'p','integration':'c'}],{})) as send:
    body={'type':'schedule','posts':[{}]};client.submit(body,root)
    with self.assertRaises(ValueError):client.submit(body,root)
    self.assertEqual(send.call_count,1)

 def test_resolved_image_bytes_url_is_sent_and_recorded(self):
  c=call();c['catalog']['endpoint']['input']['body']['image_urls']={'type':'array','items':{'type':'string'}}
  c['body']['image_urls']=['studio-ref:approved-image'];c['reference_bindings']=[{'reference_id':'approved-image','body_path':'image_urls','index':0}]
  lib=Fake();original=lib.treg
  def treg(path,*args,**kw):
   if path.startswith('/catalog/'):return c['catalog'],{}
   return original(path,*args,**kw)
  lib.treg=treg
  with tempfile.TemporaryDirectory() as root:
   result=ex.submit_take(c,root,lib,{'approved-image':'https://cdn.example.com/reviewed.png'})
   sent=lib.calls[-1][2]['body'];saved=json.loads((pathlib.Path(root)/'submission.json').read_text())
   self.assertEqual(sent['image_urls'],['https://cdn.example.com/reviewed.png'])
   self.assertEqual(saved['wire_body'],sent)
   self.assertEqual(c['body']['image_urls'],['studio-ref:approved-image'])
   self.assertEqual(result['task_id'],'known-task')
