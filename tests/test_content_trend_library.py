import importlib.util
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).resolve().parents[1] / 'skills/content-trend-research/helpers/library.py'
spec = importlib.util.spec_from_file_location('trend_library', path)
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)


def snapshot(views=100, observed='2026-11-30T12:00:00Z', retrieved='2026-11-30T12:01:00Z'):
    return {'provider': 'test.provider', 'observed_at': observed, 'retrieved_at': retrieved,
            'definition': 'public video plays', 'metrics': {'views': views}, 'evidence': 'fixture:receipt'}


def post(**changes):
    return dict({'url': 'https://www.tiktok.com/@example/video/1234567890123456789',
                 'title': 'Synthetic test fixture, not a trend', 'creator': '@example',
                 'published_at': '2026-11-29T12:00:00Z', 'evidence': ['fixture:receipt'],
                 'snapshots': [snapshot()]}, **changes)


def plan():
    return {'audience': 'Independent educators', 'goal': 'Authority', 'categories': ['Learning'],
            'industries': ['Education'], 'segments': ['Creators'], 'keywords': ['teach'],
            'platforms': ['tiktok'], 'date_range': '2026-11-01/2026-12-01', 'max_posts': 20,
            'budget_micro_usd': 2000, 'requests': [{'endpoint': 'test.posts.search', 'method': 'GET',
            'read_only': True, 'catalog_checked_at': '2026-12-01T00:00:00Z', 'catalog_evidence': 'fixture:catalog',
            'query': {'keyword': 'teach'}, 'max_cost_micro_usd': 1000, 'items_path': 'posts',
            'fields': {'url': 'url', 'title': 'title', 'published_at': 'published_at', 'views': 'views'},
            'metric_definition': 'public video plays'}]}


class EvidenceTests(unittest.TestCase):
    def test_canonical_identity(self):
        a = lib.validate_post(post(url=post()['url'] + '?tracking=123'))
        self.assertEqual(a['id'], 'tiktok:1234567890123456789')
        self.assertNotIn('?', a['url'])

    def test_malicious_urls(self):
        for url in ('javascript:alert(1)', 'https://tiktok.com.evil.test/@x/video/123',
                    'https://www.tiktok.com@evil.test/@x/video/123', 'http://www.tiktok.com/@x/video/123',
                    'https://www.instagram.com/p/a/evil', 'https://www.tiktok.com:123/@x/video/123'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                lib.validate_post(post(url=url))

    def test_missing_metrics_stay_unknown(self):
        p = lib.validate_post(post(snapshots=[snapshot(None, None)]))
        self.assertEqual(lib.performance(p)['views'], None)
        self.assertEqual(lib.performance(p)['views_per_hour'], None)

    def test_cache_receipt_is_not_growth(self):
        p = lib.validate_post(post(snapshots=[snapshot(), snapshot(100, retrieved='2026-12-01T12:00:00Z')]))
        self.assertIsNone(lib.performance(p)['views_per_hour'])

    def test_measured_growth(self):
        p = lib.validate_post(post(snapshots=[snapshot(), snapshot(340, '2026-11-30T14:00:00Z', '2026-11-30T14:01:00Z')]))
        self.assertEqual(lib.performance(p)['views_per_hour'], 120)

    def test_incompatible_provider_and_negative_correction(self):
        a, b = snapshot(), snapshot(40, '2026-11-30T14:00:00Z', '2026-11-30T14:01:00Z')
        p = lib.validate_post(post(snapshots=[a,b]))
        self.assertIn('correction', lib.performance(p)['caveat'])
        b['provider'] = 'other'
        self.assertIsNone(lib.performance(lib.validate_post(post(snapshots=[a,b])))['views_per_hour'])

    def test_baseline_evidence(self):
        p = post(baseline={'method':'median','n':3,'post_ids':['a','b','c'],'value':20,
                          'definition':'public video plays','window':'previous 30 days','evidence':['fixture']})
        self.assertEqual(lib.performance(lib.validate_post(p))['multiple'],5)
        p['baseline']['post_ids'] = ['a','a','b']
        with self.assertRaises(ValueError): lib.validate_post(p)

    def test_duplicate_import_is_idempotent(self):
        p = lib.validate_post(post())
        p['saved'] = True
        merged = lib.merge_posts([p], [post(),post()])
        self.assertEqual(len(merged),1)
        self.assertEqual(len(merged[0]['snapshots']),1)
        self.assertTrue(merged[0]['saved'])

    def test_nonfinite_metrics(self):
        for v in (float('nan'), float('inf'), -1, True, '100K'):
            with self.subTest(v=v), self.assertRaises(ValueError):
                lib.validate_post(post(snapshots=[snapshot(v)]))

    def test_epoch_mapping(self):
        self.assertEqual(lib.field({'at':0},'at|unix'),'1970-01-01T00:00:00+00:00')
        self.assertEqual(lib.field({'at':1000},'at|milliseconds'),'1970-01-01T00:00:01+00:00')

    def test_baseline_derived_from_actual_comparable_posts_only(self):
        target=lib.validate_post(post(format='demo',published_at='2026-11-26T12:00:00Z'))
        peers=[lib.validate_post(post(url=f'https://www.tiktok.com/@example/video/{n}',format='demo',
                  published_at=f'2026-11-{day}T12:00:00Z',snapshots=[snapshot(views)]))
                  for n,day,views in [(1,25,10),(2,24,20),(3,23,30)]]
        result=lib.with_baselines([target]+peers)
        self.assertEqual(result[0]['baseline']['value'],20)
        self.assertEqual(lib.performance(result[0])['multiple'],5)
        self.assertIsNone(lib.with_baselines([target]+peers[:2])[0]['baseline'])
        peers[0]['format']='different'
        self.assertIsNone(lib.with_baselines([target]+peers)[0]['baseline'])


class CollectorTests(unittest.TestCase):
    def test_budget_and_method_validation(self):
        for field, value in [('budget_micro_usd', 1), ('date_range','last week')]:
            p=plan();p[field]=value
            with self.assertRaises(ValueError):lib.validate_plan(p)
        p=plan();p['requests'][0]['method']='POST'
        with self.assertRaises(ValueError):lib.validate_plan(p)

    def test_collect_raw_normalized_and_freshness(self):
        def transport(path, query, headers):
            self.assertEqual(headers['X-Treg-Route-Max-Cost'], '0.001')
            return {'posts':[dict(post(),views=500)]}, {'x-treg-cost-micro':'900','x-treg-cache':'hit','authorization':'never-save'}
        with tempfile.TemporaryDirectory() as root:
            result=lib.collect_plan(plan(),root,transport)
            self.assertEqual(result['status'],'complete')
            self.assertEqual(result['cost_micro_usd'],900)
            self.assertIsNone(result['posts'][0]['snapshots'][0]['observed_at'])
            self.assertNotIn('authorization',Path(root,'call-0.json').read_text())
            with self.assertRaises(ValueError):lib.collect_plan(plan(),root,transport)

    def test_uncertain_cost_stops_remaining_requests(self):
        calls=[]
        def transport(*args):calls.append(args);return {'posts':[]},{}
        p=plan();p['requests']*=2
        with tempfile.TemporaryDirectory() as root:
            result=lib.collect_plan(p,root,transport)
            self.assertEqual(result['status'],'blocked')
            self.assertEqual(len(calls),1)
            self.assertTrue(Path(root,'reservation-0.json').exists())

    def test_date_filter_and_paid_exclusion(self):
        p=plan();p['requests'][0]['fields']['distribution']='distribution'
        def transport(*args):return {'posts':[dict(post(),distribution='paid'),post(published_at='2020-01-01T00:00:00Z')]},{'x-treg-cost-micro':'500'}
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(lib.collect_plan(p,root,transport)['status'],'no_data')

    def test_followers_require_provenance_and_survive_refresh(self):
        value=dict(post(),creator_followers=22000)
        with self.assertRaises(ValueError):lib.validate_post(value)
        value.update(creator_evidence='fixture:profile',creator_observed_at='2026-12-01T10:00:00Z')
        current=lib.validate_post(value)
        merged=lib.merge_posts([current],[post()])
        self.assertEqual(merged[0]['creator_followers'],22000)
        older=dict(value,creator_followers=100,creator_observed_at='2026-11-01T10:00:00Z')
        self.assertEqual(lib.merge_posts(merged,[older])[0]['creator_followers'],22000)

    def test_provider_error_is_not_empty_success(self):
        with tempfile.TemporaryDirectory() as root:
            result=lib.collect_plan(plan(),root,lambda *a: ({'success':False,'posts':[]},{'x-treg-cost-micro':'0'}))
            self.assertEqual(result['status'],'blocked')


if __name__ == '__main__': unittest.main()

class ExtendedSourceTests(unittest.TestCase):
    def test_source_aliases_and_original_urls(self):
        cases = [
            ('https://twitter.com/example/status/123?ref=hello','https://x.com/i/web/status/123','x:123'),
            ('https://www.linkedin.com/posts/person_example-activity-123-ABCD','https://www.linkedin.com/feed/update/urn:li:activity:123/','linkedin:123'),
            ('https://youtu.be/M7lc1UVf-VE?t=20','https://www.youtube.com/watch?v=M7lc1UVf-VE','youtube:M7lc1UVf-VE'),
        ]
        for original, canonical, ident in cases:
            with self.subTest(url=original):
                value=lib.validate_post(post(url=original,snapshots=[]))
                self.assertEqual(value['id'],ident);self.assertEqual(value['url'],canonical)
                self.assertEqual(value['original_url'],original)
                self.assertEqual(lib.validate_post(value),value)
                self.assertIsNone(lib.performance(value)['views'])

    def test_explicit_generic_reference_and_no_remote_fetch(self):
        from unittest.mock import patch
        with patch.object(lib,'build_opener',side_effect=AssertionError('No network during import')):
            source=lib.validate_post(post(url='https://www.heyclicky.com/changelog',source_kind='web',source_label='Product changelog',snapshots=[]))
            self.assertEqual(source['platform'],'web')
            self.assertEqual(source['source_kind'],'web')
            with self.assertRaises(ValueError):lib.validate_post(post(url=source['url']))
            source=lib.validate_post(post(url='https://github.com/farzaa/clicky/blob/main/leanring-buddy/CompanionManager.swift#L827',snapshots=[]))
            self.assertEqual(source['source_kind'],'code');self.assertTrue(source['url'].endswith('#L827'))

    def test_media_requires_evidence_and_rejects_unsafe_targets(self):
        stream='https://stream.mux.com/example.m3u8'
        media={'type':'hls','url':stream,'evidence':['fixture:source'],'checked_at':'2026-12-03T12:00:00Z','verification':'manifest_checked'}
        source=lib.validate_post(post(url=stream,source_kind='media',media=[media],snapshots=[]))
        self.assertEqual(source['media'][0]['verification'],'manifest_checked')
        self.assertEqual(source['source_kind'],'media')
        for url in ['http://example.com/a.mp4','file:///tmp/a','https://127.0.0.1/a','https://[::1]/a','https://192.168.1.1/a','https://localhost/a','https://x.local/a','https://user:pass@example.com/a','https://example.com:444/a','javascript:alert(1)']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                lib.validate_post(post(media=[dict(media,url=url)]))
        with self.assertRaises(ValueError):lib.validate_post(post(media=[dict(media,evidence=[])]))
        with self.assertRaises(ValueError):lib.validate_post(post(url=stream,source_kind='media'))
        with self.assertRaises(ValueError):lib.validate_post(post(original_url='https://x.com/example/status/123'))

    def test_code_metrics_do_not_become_video_performance(self):
        snap=snapshot();snap['metrics']={'stars':123,'forks':5};snap['definition']='repository stars and forks'
        source=lib.validate_post(post(url='https://github.com/example/project',snapshots=[snap]))
        self.assertEqual(source['snapshots'][0]['metrics']['stars'],123)
        self.assertIsNone(lib.performance(source)['views']);self.assertIsNone(lib.performance(source)['multiple'])
        self.assertIsNone(lib.with_baselines([source])[0]['baseline'])

    def test_source_metadata_survives_refresh(self):
        value=post(url='https://x.com/person/status/123',snapshots=[],provenance=[{'url':'https://example.com/source','checked_at':'2026-12-03T12:00:00Z','note':'Caption only; playback unknown'}],gaps=['No transcript'])
        first=lib.merge_posts([], [value]);second=lib.merge_posts(first,[post(url='https://x.com/i/web/status/123',snapshots=[])])
        self.assertEqual(second[0]['provenance'],first[0]['provenance'])
        self.assertEqual(second[0]['original_url'],value['url']);self.assertEqual(second[0]['gaps'],['No transcript'])
        self.assertEqual(len(lib.merge_posts(second,[value])),1)

    def test_bounded_treg_plan_can_collect_new_source(self):
        p=plan();p['platforms']=['x','linkedin','youtube','github','web','media']
        with tempfile.TemporaryDirectory() as root:
            result=lib.collect_plan(p,root,lambda *args: ({'posts':[{'url':'https://x.com/person/status/123','title':'fixture','published_at':'2026-11-29T12:00:00Z','views':None}]},{'x-treg-cost-micro':'0'}))
            self.assertEqual(result['status'],'complete');self.assertEqual(result['posts'][0]['platform'],'x')

class ReadOnlyPostTests(unittest.TestCase):
    def request_plan(self):
        p=plan();p['platforms']=['x'];p['requests'][0].update(endpoint='treg.x.user.posts',method='POST',capability='x.user.posts',body={'username':'example'},query={},response_mode='evidence',purpose='profile_samples',items_path='output.posts',fields={})
        return p
    def catalog(self,**changes):
        return {'endpoint':dict(id='treg.x.user.posts',method='POST',kind='routed',capability='x.user.posts',input={'body':{'username':{'required':True}}},**changes)}
    def test_post_body_and_raw_receipts(self):
        calls=[]
        def transport(path,query,headers=None,**kw):
            calls.append((path,query,kw))
            if path.startswith('/catalog/'):return self.catalog(),{}
            self.assertEqual(kw,{'method':'POST','body':{'username':'example'}})
            return {'output':{'posts':[{'text':'Authored writing','url':'https://x.com/example/status/123'}]},'_treg':{'served_by':'provider'}},{'x-treg-cost-micro':'500','x-treg-served-by':'provider'}
        with tempfile.TemporaryDirectory() as root:
            r=lib.collect_plan(self.request_plan(),root,transport)
            self.assertEqual(r['status'],'complete');self.assertEqual(r['posts'],[])
            e=r['collection_evidence'][0];self.assertEqual(e['purpose'],'profile_samples');self.assertTrue(Path(e['receipt']).exists())
            self.assertEqual(r['cost_micro_usd'],500);self.assertEqual(len(calls),2)
            with self.assertRaises(ValueError):lib.collect_plan(self.request_plan(),root,transport)
    def test_catalog_mismatch_never_calls_provider(self):
        for key,value in [('method','GET'),('capability','x.post.create'),('id','other'),('kind','action')]:
            calls=[]
            def transport(path,*a,**kw):
                calls.append(path);cat=self.catalog();cat['endpoint'][key]=value;return cat,{}
            with tempfile.TemporaryDirectory() as root:
                r=lib.collect_plan(self.request_plan(),root,transport)
                self.assertEqual(r['status'],'blocked');self.assertEqual(len(calls),1)
    def test_nested_secrets_and_unknown_fields(self):
        p=self.request_plan();p['requests'][0]['body']['extra']={'api_key':'do-not-store'}
        with self.assertRaises(ValueError):lib.validate_plan(p)
        p=self.request_plan();p['requests'][0]['body']['unknown']='x'
        with self.assertRaises(ValueError):lib.verify_read_catalog(p['requests'][0],self.catalog())
    def test_pending_incomplete_and_failed_are_not_success(self):
        for data,headers in [({'output':{'posts':[]},'_treg':{'incomplete':True}},{}),({'output':{'posts':[]}}, {'http_status':'202'}),({'output':{'posts':[]}}, {'x-treg-upstream-failed':'1'})]:
            def transport(path,*a,**kw):
                if path.startswith('/catalog/'):return self.catalog(),{}
                return data,dict({'x-treg-cost-micro':'0'},**headers)
            with tempfile.TemporaryDirectory() as root:
                self.assertEqual(lib.collect_plan(self.request_plan(),root,transport)['status'],'blocked')
    def test_empty_evidence_is_no_data(self):
        def transport(path,*a,**kw):
            if path.startswith('/catalog/'):return self.catalog(),{}
            return {'output':{'posts':[]}},{'x-treg-cost-micro':'0'}
        with tempfile.TemporaryDirectory() as root:
            result=lib.collect_plan(self.request_plan(),root,transport)
            self.assertEqual(result['status'],'no_data')
            self.assertEqual(result['collection_evidence'][0]['row_count'],0)
            self.assertEqual(result['collection_evidence'][0]['scope_status'],'empty')

    def test_miss_with_failed_fallback_is_not_genuine_no_data(self):
        def transport(path,*a,**kw):
            if path.startswith('/catalog/'):return self.catalog(),{}
            return {'output':{'posts':[]},'_treg':{'outcome':'miss','tried':[{'outcome':'miss','status':200},{'outcome':'rejected','status':400}]}},{'x-treg-cost-micro':'100'}
        with tempfile.TemporaryDirectory() as root:
            result=lib.collect_plan(self.request_plan(),root,transport)
            self.assertEqual(result['status'],'blocked')
            self.assertEqual(result['cost_micro_usd'],100)
            self.assertEqual(result['collection_evidence'][0]['scope_status'],'empty_partial')
            self.assertTrue(result['gaps'])
