import importlib.util
import pathlib
import unittest
import copy
P=pathlib.Path(__file__).resolve().parents[1]/'skills/analytics-dashboard/helpers/social.py'
spec=importlib.util.spec_from_file_location('social',P);social=importlib.util.module_from_spec(spec);spec.loader.exec_module(social)

def row(**kw):
 r=dict(account='example',platform='linkedin',source='fixture export',source_kind='owned_report',source_url='https://example.com/report',definition='Exact-window owned report; synthetic test fixture',evidence='fixture:report',scope='account',distribution='organic',period='window',resource_id='example',collected_at='2026-12-06T12:00:00Z',window_start='2026-12-01T00:00:00Z',window_end='2026-12-06T23:59:59Z',metrics={'views':1000,'follows':5,'profile_visits':20,'impressions':2000,'likes':10,'bookmarks':15})
 r.update(kw);return r

def dash(rows,**kw):return social.dashboard([social.validate(r) for r in rows],'example','linkedin','2026-12-01','2026-12-06','organic',**kw)
class AnalyticsTests(unittest.TestCase):
 def test_rates_exact_scope_and_window(self):
  d=dash([row(),row(account='other',metrics={'views':99999}),row(platform='x',metrics={'views':99999}),row(distribution='paid',metrics={'views':99999})]);self.assertEqual(d['metrics']['views'],1000);self.assertEqual(d['follows_per_10k_views'],50);self.assertEqual(d['profile_to_follow'],.25);self.assertEqual(d['save_like_ratio'],1.5)
 def test_missing_and_zero_denominators(self):
  d=dash([row(metrics={'views':0,'follows':0,'bookmarks':0})]);self.assertIsNone(d['follows_per_10k_views']);self.assertIsNone(d['profile_to_follow']);self.assertIsNone(d['metrics']['saves'])
 def test_overlap_never_sum_and_wrong_window_unknown(self):
  d=dash([row(),row(collected_at='2026-12-06T13:00:00Z',metrics={'views':1500})]);self.assertEqual(d['metrics']['views'],1500)
  self.assertIsNone(dash([row(window_start='2026-11-01T00:00:00Z')])['metrics']['views'])
  self.assertIsNone(dash([row(window_start='2026-12-01T12:00:00Z')])['metrics']['views'])
 def test_invalid_and_replay(self):
  for m in ({'views':-1},{'views':float('nan')},{'views':True},{'fake':1}):
   with self.assertRaises(ValueError):social.validate(row(metrics=m))
  r=social.validate(row());self.assertEqual(len(social.merge([r],[row()])),1)
 def test_public_profile_cannot_fill_private_totals(self):
  d=dash([row(scope='account',period='snapshot',window_start=None,window_end=None,source_kind='public',metrics={'followers':42,'views':999})]);self.assertEqual(d['followers'],42);self.assertIsNone(d['metrics']['views'])
 def test_quadrants_require_all_fields_and_dates(self):
  r=row(scope='post',period='lifetime',window_start=None,window_end=None,published_at='2026-12-03T00:00:00Z',resource_id='p1',metrics={'views':2000,'followers':50,'likes':5,'bookmarks':10})
  d=dash([r]);self.assertEqual(d['points'][0]['quadrant'],'Reach + saves');self.assertEqual(d['median_post_views'],2000)
  r['metrics'].pop('followers');self.assertIsNone(dash([r])['points'][0]['quadrant']);r.pop('published_at');self.assertEqual(dash([r])['post_count'],0)
 def test_negative_follower_change_kept_as_snapshot_difference(self):
  a=row(period='snapshot',window_start=None,window_end=None,metrics={'followers':20},collected_at='2026-12-02T00:00:00Z');b=dict(a,metrics={'followers':15},collected_at='2026-12-03T00:00:00Z');d=dash([a,b]);self.assertEqual(d['follower_captures'][-1]['value']-d['follower_captures'][0]['value'],-5)
 def test_malformed_filters(self):
  with self.assertRaises(ValueError):dash([],reach_threshold=float('nan'))
  with self.assertRaises(ValueError):dash([],save_metric='views')

 def test_sample_completeness_and_nearby_denominator(self):
  p=row(scope='post',period='lifetime',window_start=None,window_end=None,published_at='2026-12-03T00:00:00Z',resource_id='p',metrics={'views':200,'likes':5,'bookmarks':1})
  profile=row(period='snapshot',window_start=None,window_end=None,metrics={'followers':100},evidence='fixture:profile')
  d=dash([p,profile]);self.assertEqual(d['points'][0]['x'],2);self.assertEqual(d['points'][0]['denominator_evidence'],'fixture:profile');self.assertEqual(d['sample_metrics']['views'],200)
  q=dict(p,resource_id='q',metrics={'likes':1});d=dash([p,q,profile]);self.assertIsNone(d['sample_metrics']['views']);self.assertEqual(d['median_view_count'],1)
  profile['collected_at']='2026-12-02T00:00:00Z';self.assertIsNone(dash([p,profile])['points'][0]['x'])
 def test_timestamp_offsets_order_chronologically(self):
  p=row(period='snapshot',window_start=None,window_end=None,metrics={'followers':20},collected_at='2026-12-06T10:00:00+02:00')
  q=dict(p,metrics={'followers':21},collected_at='2026-12-06T09:00:00Z')
  self.assertEqual(dash([p,q])['followers'],21)

class CollectionTests(unittest.TestCase):
 def test_live_catalog_checked_for_get_before_call(self):
  from tempfile import TemporaryDirectory
  class Lib:
   def validate_plan(self,p):return p
   def safe_capability(self,c):return c=='x.user.profile'
   def verify_read_catalog(self,r,c):raise ValueError('Catalog changed')
   def collect_plan(self,*a,**kw):raise AssertionError('Collection must not run')
  p={'requests':[{'method':'GET','endpoint':'example','capability':'x.user.profile','response_mode':'evidence','fields':{'followers':'followers'},'analytics':{'account':'a','platform':'x','source_url':'https://example.com','definition':'Fixture','scope':'account','distribution':'unknown'}}]}
  with TemporaryDirectory() as tmp:
   with self.assertRaisesRegex(ValueError,'Catalog changed'):social.collect(p,pathlib.Path(tmp),Lib(),lambda *a:({},{}))
