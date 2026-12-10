import importlib.util,unittest
from pathlib import Path
p=Path(__file__).parents[1]/'skills/content-delivery/helpers/references.py'
s=importlib.util.spec_from_file_location('refs',p);refs=importlib.util.module_from_spec(s);s.loader.exec_module(refs)
def call():return {'catalog':{'input':{'body':{'input':{'type':'object','properties':{'image_urls':{'type':'array','items':{'type':'string'}}}}}}},'body':{'input':{'image_urls':['studio-ref:r']}},'reference_bindings':[{'reference_id':'r','body_path':'input.image_urls','index':0}]}
class ReferenceBindings(unittest.TestCase):
 def test_exact_native_resolution(self):
  c=call();body=refs.resolve(c,{'r':'https://cdn.example.com/a.png'});self.assertEqual(body['input']['image_urls'],['https://cdn.example.com/a.png']);self.assertEqual(c['body']['input']['image_urls'],['studio-ref:r'])
 def test_unknown_schema_path_rejected(self):
  c=call();c['catalog']['input']['body']={}
  with self.assertRaises(ValueError):refs.bindings(c)
 def test_missing_binding_rejected(self):
  c=call();c['reference_bindings']=[]
  with self.assertRaises(ValueError):refs.bindings(c)
 def test_duplicate_slot_rejected(self):
  c=call();c['reference_bindings']*=2
  with self.assertRaises(ValueError):refs.bindings(c)
 def test_missing_hosted_reference_rejected(self):
  with self.assertRaises(ValueError):refs.resolve(call(),{})
 def test_credential_url_rejected(self):
  with self.assertRaises(ValueError):refs.resolve(call(),{'r':'https://user:pass@cdn.example/a.png'})
