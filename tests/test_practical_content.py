import importlib.util,json,tempfile,subprocess,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'skills/content-trend-research'
spec=importlib.util.spec_from_file_location('practical_library',ROOT/'helpers/library.py');lib=importlib.util.module_from_spec(spec);spec.loader.exec_module(lib)
def post():
 return lib.validate_post({'url':'https://x.com/example/status/123','published_at':'2026-12-01T12:00:00Z','creator_followers':100,'creator_observed_at':'2026-12-02T12:00:00Z','creator_evidence':['fixture:account'],'evidence':['fixture:post'],'snapshots':[{'provider':'fixture','evidence':'fixture:metrics','retrieved_at':'2026-12-02T12:00:00Z','observed_at':'2026-12-02T12:00:00Z','definition':'Public post views','metrics':{'views':2000,'bookmarks':40,'likes':10}}]})
class PracticalTests(unittest.TestCase):
 def test_distinct_ratios_and_unknown_saves(self):
  p=post();s=lib.practical_signals(p,{'min_views_per_follower':20,'min_bookmarks_per_view':.01},'2026-12-03T12:00:00Z')
  self.assertEqual(s['match'],'pass');self.assertEqual(s['bookmarks_per_view'],.02);self.assertEqual(s['views_per_follower'],20);self.assertIsNone(s['saves']);self.assertIsNone(lib.performance(p)['multiple'])
  self.assertEqual(lib.practical_signals(p,{'min_saves_per_view':0})['match'],'unknown')
 def test_zero_and_missing_denominators_never_invent_rates(self):
  p=post();p['creator_followers']=0;p['snapshots'][0]['metrics']['views']=0
  s=lib.practical_signals(p);self.assertIsNone(s['views_per_follower']);self.assertIsNone(s['bookmarks_per_view']);self.assertEqual(s['match'],'not_filtered')
 def test_thresholds_validate_and_fail_independently(self):
  for policy in [{'min_views':-1},{'min_views':True},{'fake':1},{'min_views':float('nan')},{'min_saves_per_view':2}]:
   with self.assertRaises(ValueError):lib.validate_discovery_policy(policy)
  self.assertEqual(lib.practical_signals(post(),{'max_followers':50,'min_saves_per_view':.1})['match'],'fail')
 def test_cli_works_without_studio_or_network(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'library.json').write_text(json.dumps({'posts':[post()]}))
   subprocess.run([sys.executable,str(ROOT/'helpers/assess_content.py'),str(root/'library.json'),'--output',str(root/'signals.json')],check=True)
   data=json.loads((root/'signals.json').read_text());self.assertEqual(data['references'][0]['signals']['bookmarks'],40)
