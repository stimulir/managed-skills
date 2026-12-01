import copy
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('ad_library',Path(__file__).resolve().parents[1]/'skills/competitor-ad-research/helpers/library.py')
lib=importlib.util.module_from_spec(spec);spec.loader.exec_module(lib)

def raw():
    return {'status':'complete','retrieved_at':'2026-12-01T10:00:00Z','provenance':{'provider':'adradar','tool':'adradar_collect','request_arguments':{'page_id':'123','country':'GB','max_scrolls':3}},'ads':[{'ad_id':'456','page_name':'Fixture','source_url':'https://www.facebook.com/ads/library/?id=456','text':'Test only','active':True,'started_running_on':'2026-11-01','media':[{'type':'video','url':'https://example.com/fixture.mp4'}]}]}

class AdLibraryTests(unittest.TestCase):
    def test_preserves_observation_and_distinct_metrics(self):
        card=lib.normalize_result(raw(),'fixture:raw')['ads'][0]
        self.assertEqual(card['observations'][0]['retrieved_at'],raw()['retrieved_at'])
        self.assertEqual(card['media'][0]['type'],'video')
        self.assertEqual(lib.metrics(card)['days_since_start'],30)
        self.assertIsNone(lib.metrics(card)['views'])

    def test_missing_clock_stays_unknown(self):
        value=raw();value.pop('retrieved_at')
        result=lib.normalize_result(value,'fixture:raw')
        self.assertTrue(result['gaps']);self.assertIsNone(lib.metrics(result['ads'][0])['days_since_start'])

    def test_older_replay_preserves_newer_creative_and_saved(self):
        current=lib.normalize_result(raw(),'fixture:new')['ads'];current[0]['saved']=True
        value=raw();value['retrieved_at']='2026-11-25T10:00:00Z';value['ads'][0]['text']='Old';value['ads'][0]['active']=False
        merged=lib.merge(current,lib.normalize_result(value,'fixture:old')['ads'])
        self.assertEqual(merged[0]['text'],'Test only');self.assertTrue(merged[0]['saved']);self.assertTrue(merged[0]['active'])
        self.assertEqual(len(merged[0]['observations']),2)

    def test_source_and_media_urls_rejected(self):
        for url in ('javascript:alert(1)','https://evil.test/ads/library/?id=456','https://www.facebook.com/ads/library/?id=789'):
            value=raw();value['ads'][0]['source_url']=url
            with self.assertRaises(ValueError):lib.normalize_result(value,'fixture:bad')
        value=raw();value['ads'][0]['media'][0]['url']='http://example.com/video'
        with self.assertRaises(ValueError):lib.normalize_result(value,'fixture:bad')

    def test_empty_scrape_is_not_verified_absence(self):
        value=raw();value['ads']=[]
        with self.assertRaises(ValueError):lib.normalize_result(value,'fixture:raw')
        value['status']='blocked';self.assertEqual(lib.normalize_result(value,'fixture:raw')['status'],'blocked')
        value['status']='no_data';self.assertEqual(lib.normalize_result(value,'fixture:raw')['ads'],[])

    def test_scope_and_exact_advertiser(self):
        plan={'advertiser':'Fixture','page_id':'123','page_id_source':'https://www.facebook.com/123','country':'GB','max_scrolls':3,'goal':'Research'}
        value=raw();value['provenance']['request_arguments']['country']='US'
        with self.assertRaises(ValueError):lib.normalize_result(value,'fixture:raw',plan)
        value=raw();value['ads'][0]['page_name']='Different'
        result=lib.normalize_result(value,'fixture:raw',plan)
        self.assertEqual(result['ads'],[]);self.assertEqual(result['counts']['excluded_advertiser_records'],1)

if __name__=='__main__':unittest.main()
