import importlib.util,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('previews',Path(__file__).parents[1]/'skills/content-trend-research/helpers/previews.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PNG=b'\x89PNG\r\n\x1a\nfixture'
POST={'id':'instagram:ABC','platform':'instagram','url':'https://www.instagram.com/p/ABC/','thumbnail':'https://cdn.example/expired'}
class PreviewTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.calls=[]
 def fetch(self,url):
  if url.endswith('expired'):raise ValueError('Image host returned HTTP 403')
  return PNG,'.png'
 def request(self,path,query,headers=None,**kwargs):
  self.calls.append(path)
  if path.startswith('/catalog/'):return {'endpoint':{'id':'treg.instagram.post.detail','method':'POST','capability':'instagram.post.detail','kind':'routed','input':{'body':{'url':{}}}}},{}
  return {'output':{'shortcode':'ABC'},'raw':{'image_versions2':{'candidates':[{'url':'https://cdn.example/fresh'}]}}},{'x-treg-cost-micro':'1000'}
 def test_refresh_then_restart_serves_cache_without_network_or_paid_calls(self):
  cache=m.Cache(self.root/'cache',self.fetch);r=cache.refresh([POST],self.root/'run',request_fn=self.request)
  self.assertEqual(r['cached'],1);self.assertEqual(r['cost_micro_usd'],1000)
  cached=m.Cache(self.root/'cache',lambda u:self.fail('network on cached image'))
  self.assertEqual(cached.file(POST['id']).read_bytes(),PNG)
  cached.refresh([POST],self.root/'next',request_fn=lambda *a,**k:self.fail('paid cache read'))
 def test_failed_download_remains_explicit(self):
  cache=m.Cache(self.root/'cache',self.fetch);cache.store(POST,[POST['thumbnail']]);self.assertEqual(cache.describe(POST)['status'],'unavailable');self.assertIn('403',cache.describe(POST)['last_error'])
 def test_uncertain_paid_call_stops_and_is_not_replayed(self):
  def request(path,*a,**k):
   if path.startswith('/call/'):raise TimeoutError('uncertain')
   return self.request(path,*a,**k)
  cache=m.Cache(self.root/'cache',self.fetch);r=cache.refresh([POST,dict(POST,id='instagram:DEF')],self.root/'run',request_fn=request)
  self.assertEqual(len(r['results']),1);self.assertEqual(r['results'][0]['status'],'reconcile')
  again=cache.refresh([POST],self.root/'next',request_fn=lambda *a,**k:self.fail('uncertain replay'))
  self.assertEqual(again['results'][0]['status'],'reconcile')
 def test_different_post_is_rejected(self):
  def request(path,*a,**k):
   data,headers=self.request(path,*a,**k)
   if path.startswith('/call/'):data['output']['shortcode']='OTHER'
   return data,headers
  c=m.Cache(self.root/'cache',self.fetch);self.assertEqual(c.refresh([POST],self.root/'run',request_fn=request)['cached'],0)
 def test_extract_media_not_avatars(self):
  data={'owner':{'image':'https://bad/avatar'},'video':{'cover':{'url_list':['https://good/cover']}}}
  self.assertEqual(m.image_candidates(data),['https://good/cover'])
 def test_bytes_and_addresses(self):
  with self.assertRaises(ValueError):m.image_type(b'<svg onload="evil"/>')
  for url in ['http://example.org/a','https://user:pass@example.org/a','https://127.0.0.1/a']:
   with self.assertRaises(ValueError):m.download(url)
  with patch.object(m.socket,'getaddrinfo',return_value=[(2,1,6,'',('10.0.0.1',443))]):
   with self.assertRaises(ValueError):m.download('https://example.org/image')
 def test_missing_cache_file_does_not_claim_cached(self):
  c=m.Cache(self.root/'cache',self.fetch);c.store(POST,['https://cdn.example/fresh']);c.file(POST['id']).unlink();self.assertNotEqual(c.describe(POST)['status'],'cached')
