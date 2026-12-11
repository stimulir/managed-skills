import copy,json,pathlib,tempfile,unittest
from unittest.mock import patch
from test_content_delivery import ex,Fake

def dreamina():return {'id':'image','shot_id':'s1','provider':'dreamina','media_type':'image','canvas_id':'11111111-1111-4111-8111-111111111111','max_credits':20,'body':{'model':'inspected-model','mode':'i2i','prompt':'Preserve the subject','references':['studio-ref:r']},'reference_bindings':[{'reference_id':'r','body_path':'references','index':0}]}
class NativeTests(unittest.TestCase):
 def test_units_and_reference_binding(self):
  c=dreamina();p={'budget_micro_usd':0,'budget_credits':20,'calls':[c]};self.assertEqual(ex.validate_generation(p),p)
  p['budget_credits']=19
  with self.assertRaisesRegex(ValueError,'credit'):ex.validate_generation(p)
  c['reference_bindings'][0]['index']=1
  with self.assertRaises(ValueError):ex.native.bindings(c)
 def test_flux_and_reference_drop_rejected(self):
  c={'provider':'stimulir','body':{'model':'openweight/black-forest-labs/flux-3-image-klein','prompt':'Test'},'max_cost_micro_usd':1,'cost_enforcement':'estimate_only'}
  with self.assertRaisesRegex(ValueError,'FLUX'):ex.native.validate(c)
  c['body']['model']='gpt-image-2';c['body']['images']=['r']
  with self.assertRaisesRegex(ValueError,'text-to-image'):ex.native.validate(c)
 def test_uploaded_bytes_and_same_submission_after_timeout(self):
  with tempfile.TemporaryDirectory() as tmp:
   source=pathlib.Path(tmp)/'r.png';source.write_bytes(b'fixture bytes')
   root=pathlib.Path(tmp)/'take';calls=[]
   def cli(args,timeout=90):
    calls.append(args)
    if args[:2]==['resource','upload']:
     self.assertEqual(pathlib.Path(args[args.index('--file')+1]).read_bytes(),b'fixture bytes')
     return 0,{'ok':True,'data':{'resourceId':'22222222-2222-4222-8222-222222222222'}}
    raise TimeoutError()
   with patch.object(ex.native,'cli',side_effect=cli):
    with self.assertRaises(TimeoutError):ex.submit_take(dreamina(),root,Fake(),{'r':source})
    original=json.loads((root/'result.json').read_text())['task_id']
    self.assertEqual(calls[-1][calls[-1].index('--submit-id')+1],original)
    with self.assertRaisesRegex(ValueError,'reconcile'):ex.submit_take(dreamina(),root,Fake(),{'r':source})
   with patch.object(ex.native,'checked',return_value={'state':'running','resources':[]}) as read:
    self.assertEqual(ex.poll_take(json.loads((root/'result.json').read_text()),root,Fake())['state'],'pending')
    self.assertIn(original,read.call_args.args[0])
 def test_empty_success_is_not_complete(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(ex.native,'checked',return_value={'state':'succeeded','resources':[]}):
   r=ex.poll_take({'provider':'dreamina','task_id':'original','canvas_id':'canvas','media_type':'image'},tmp,Fake())
   self.assertNotEqual(r['state'],'complete')
 def test_credit_stop_preserves_original_node_and_submit(self):
  c=dreamina();c['body'].update(mode='t2i',references=[]);c['reference_bindings']=[]
  with tempfile.TemporaryDirectory() as tmp,patch.object(ex.native,'cli',return_value=(10,{'partialData':{'items':[{'nodeId':'node_original'}]},'creditConfirmation':{'minimumCreditCeiling':30}})):
   r=ex.submit_take(c,tmp,Fake());self.assertEqual(r['state'],'awaiting_confirmation');self.assertEqual(r['node_id'],'node_original');self.assertEqual(r['minimum_credits'],30)
 def test_completed_local_asset_requires_actual_file(self):
  with tempfile.TemporaryDirectory() as tmp:
   def checked(args):
    if args[:2]==['operation','status']:return {'state':'succeeded','resources':[{'resourceId':'resource','state':'succeeded','format':'png'}]}
    pathlib.Path(args[args.index('--output')+1]).write_bytes(b'output bytes');return {}
   with patch.object(ex.native,'checked',side_effect=checked):
    r=ex.poll_take({'provider':'dreamina','task_id':'original','canvas_id':'canvas','media_type':'image'},tmp,Fake())
   self.assertEqual(r['state'],'complete');self.assertEqual(len(r['local_assets']),1)
 def test_cli_error_json_on_stderr_preserves_credit_gate(self):
  import subprocess
  with patch.object(ex.native,'command',return_value='/trusted/dreamina'),patch.object(ex.native.subprocess,'run',return_value=subprocess.CompletedProcess([],10,'',json.dumps({'ok':False,'creditConfirmation':{'minimumCreditCeiling':40}}))):
   code,body=ex.native.cli(['node','run']);self.assertEqual(code,10);self.assertEqual(body['creditConfirmation']['minimumCreditCeiling'],40)
 def test_restart_recovers_saved_submit_identity(self):
  with tempfile.TemporaryDirectory() as tmp:
   pathlib.Path(tmp,'result.json').write_text(json.dumps({'provider':'dreamina','task_id':'durable','canvas_id':'canvas','media_type':'image','state':'unknown'}))
   with patch.object(ex.native,'checked',return_value={'state':'running','resources':[]}) as read:
    result=ex.native.poll({'provider':'dreamina','state':'unknown'},tmp,Fake());self.assertEqual(result['task_id'],'durable');self.assertIn('durable',read.call_args.args[0])
