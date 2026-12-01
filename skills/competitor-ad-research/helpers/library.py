"""Normalize the existing adradar_collect contract for the shared Content Studio.

No browser, CLI, credentials or external requests. Preserve source observation clocks.
"""
from datetime import datetime, timezone, date
from urllib.parse import urlsplit, parse_qs
import copy
import hashlib
import json
import re


def stamp(value):
    d = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise ValueError('AdRadar timestamp requires a timezone')
    return d


def https(value):
    if not value:
        return ''
    p = urlsplit(value)
    if p.scheme != 'https' or not p.hostname or p.username or p.password:
        raise ValueError('Expected credential-free HTTPS URL')
    return value


def library_url(value, ad_id=None):
    https(value)
    p = urlsplit(value)
    if p.hostname not in ('facebook.com', 'www.facebook.com') or p.path.rstrip('/') != '/ads/library' or p.port not in (None,443):
        raise ValueError('Expected a returned Meta Ad Library URL')
    ids = parse_qs(p.query).get('id', [])
    if ids and (len(ids) != 1 or ids[0] != ad_id):
        raise ValueError('Ad ID disagrees with source URL')
    return value


def validate_plan(plan):
    if not isinstance(plan, dict):
        raise ValueError('Ad plan must be an object')
    if not isinstance(plan.get('advertiser'),str) or not plan['advertiser'].strip():
        raise ValueError('Verified advertiser name required')
    if not re.fullmatch(r'[0-9]{1,32}', plan.get('page_id','')):
        raise ValueError('Verified numeric advertiser page ID required')
    if not re.fullmatch(r'ALL|[A-Z]{2}',plan.get('country','')):
        raise ValueError('Country must be two uppercase letters or ALL')
    if type(plan.get('max_scrolls')) is not int or not 1 <= plan['max_scrolls'] <= 20:
        raise ValueError('max_scrolls must be 1–20')
    https(plan.get('page_id_source',''))
    if not plan.get('page_id_source') or not plan.get('goal'):
        raise ValueError('Page-ID verification source and research goal required')
    return plan


def normalize_result(result, evidence_ref, plan=None):
    if not isinstance(result,dict) or result.get('status') not in ('complete','no_data','blocked'):
        raise ValueError('Expected an adradar_collect result, including its status')
    rows = result.get('ads')
    if not isinstance(rows,list) or len(rows)>500 or any(not isinstance(x,dict) for x in rows):
        raise ValueError('Expected at most 500 returned ad records')
    if result['status'] == 'no_data' and rows:
        raise ValueError('no_data cannot contain ad records')
    if result['status'] == 'complete' and not rows:
        raise ValueError('Empty complete scrape is not verified no_data')
    provenance = result.get('provenance') or {}
    if provenance.get('provider') != 'adradar' or provenance.get('tool') != 'adradar_collect':
        raise ValueError('AdRadar provider/tool provenance required')
    args = provenance.get('request_arguments') or {}
    if plan:
        validate_plan(plan)
        if any(args.get(k) != plan[k] for k in ('page_id','country','max_scrolls')):
            raise ValueError('Returned connector scope differs from the approved ad plan')
    retrieved = result.get('retrieved_at')
    if retrieved:
        stamp(retrieved)
    gaps = [] if retrieved else ['Original collection time missing; dates remain unknown']
    if result.get('reason'):
        gaps.append(str(result['reason']))
    ads, excluded = [], 0
    for row in rows:
        if plan and row.get('page_name') != plan['advertiser']:
            excluded += 1
            continue
        ad_id = str(row.get('ad_id') or '')
        if not re.fullmatch(r'\d{1,128}',ad_id):
            gaps.append('Excluded ad with missing/non-numeric ID')
            continue
        url = row.get('source_url') or result.get('source_url')
        if not url:
            gaps.append(f'{ad_id}: no returned source URL')
            continue
        library_url(url,ad_id)
        started = row.get('started_running_on')
        if started:
            date.fromisoformat(started)
        active = row.get('active')
        if active is not None and type(active) is not bool:
            raise ValueError('Ad activity must be boolean or unknown')
        for key in ('first_seen_at','last_seen_at'):
            if row.get(key):
                stamp(row[key])
        media = row.get('media')
        if media is not None and not isinstance(media,list):
            raise ValueError('Ad media must be an array or unknown')
        media = [{'type': m.get('type') if m.get('type') in ('image','video') else 'unknown', 'url':https(m.get('url'))}
                 for m in (media or []) if isinstance(m,dict) and m.get('url')]
        observation = {'retrieved_at':retrieved,'active':active,'started_running_on':started,
                       'first_seen_at':row.get('first_seen_at'),'last_seen_at':row.get('last_seen_at'),
                       'provenance':copy.deepcopy(provenance),'evidence':evidence_ref}
        text = str(row.get('text') or '')
        ads.append({'id':'meta-ad:'+ad_id,'ad_id':ad_id,'platform':'meta','distribution':'paid','publisher':'brand',
                    'url':url,'source_kind':'ad' if parse_qs(urlsplit(url).query).get('id') else 'collection',
                    'creator':row.get('page_name') or '', 'title':text[:160] or 'Creative text unavailable',
                    'text':text,'thumbnail':next((m['url'] for m in media if m['type']=='image'),''),
                    'media':media,'media_status':'unknown' if row.get('media') is None else 'returned' if media else 'none_returned',
                    'format':'video' if any(m['type']=='video' for m in media) else 'image' if media else '',
                    'category':'','industry':'','segment':'','fit':'','pattern':'',
                    'country':args.get('country') or provenance.get('country'), 'page_id':args.get('page_id') or provenance.get('page_id'),
                    'active':active,'started_running_on':started,'published_at':None,
                    'evidence':[evidence_ref], 'observations':[observation]})
    return {'ads':merge([],ads), 'status':result['status'], 'gaps':gaps,
            'counts':{'returned_records':len(rows),'excluded_advertiser_records':excluded,
                      'matched_records':len(rows)-excluded,'normalized_unique_ads':len({a['id'] for a in ads})}}


def merge(existing, incoming):
    indexed = {a['id']:copy.deepcopy(a) for a in existing}
    for a in incoming:
        a=validate_ad(a)
        old=indexed.get(a['id'])
        if old:
            # Replays append history but never replace a fresher creative or status.
            latest=lambda value: max((stamp(o['retrieved_at']) for o in value['observations'] if o.get('retrieved_at')),default=datetime.min.replace(tzinfo=timezone.utc))
            observations={hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest():o for o in old['observations']+a['observations']}
            if latest(old)>latest(a):
                a=copy.deepcopy(old)
            a['observations']=list(observations.values())
            a['saved']=old.get('saved',False)
            for k in ('category','industry','segment','fit','pattern'):
                a[k]=old.get(k) or a.get(k,'')
        indexed[a['id']]=a
    return list(indexed.values())


def validate_ad(value):
    a=copy.deepcopy(value)
    if not re.fullmatch(r'\d{1,128}',str(a.get('ad_id',''))) or a.get('id')!='meta-ad:'+a['ad_id']:
        raise ValueError('Invalid ad identity')
    library_url(a.get('url',''),a['ad_id'])
    if a.get('platform')!='meta' or a.get('distribution')!='paid':
        raise ValueError('Ad card must be explicitly paid Meta evidence')
    if not isinstance(a.get('evidence'),list) or not a['evidence']:
        raise ValueError('Ad evidence references required')
    https(a.get('thumbnail'))
    for m in a.get('media',[]):
        if m.get('type') not in ('image','video','unknown'):
            raise ValueError('Unsupported ad media')
        https(m['url'])
    if not isinstance(a.get('observations'),list) or not a['observations']:
        raise ValueError('Ad observations required')
    for o in a['observations']:
        if o.get('retrieved_at'):stamp(o['retrieved_at'])
        if o.get('started_running_on'):date.fromisoformat(o['started_running_on'])
        if o.get('active') is not None and type(o['active']) is not bool:
            raise ValueError('Invalid activity value')
        if not o.get('evidence') or o.get('provenance',{}).get('provider')!='adradar':
            raise ValueError('AdRadar observation provenance required')
    for key in ('title','creator','text','format','category','industry','segment','fit','pattern'):
        if not isinstance(a.get(key,''),str):raise ValueError('Ad text fields must be strings')
    return a


def metrics(ad):
    observations=sorted((o for o in ad['observations'] if o.get('retrieved_at')),key=lambda o:stamp(o['retrieved_at']))
    latest=observations[-1] if observations else {}
    started=latest.get('started_running_on')
    days=None
    if started and latest.get('retrieved_at'):
        delta=(stamp(latest['retrieved_at']).date()-date.fromisoformat(started)).days
        if delta>=0:
            days=delta
    return {'days_since_start':days, 'observed_at':latest.get('retrieved_at'),
            'active':latest.get('active'), 'views':None,'multiple':None,'views_per_hour':None,
            'caveat':'Days since the publisher-reported start at collection time; not continuous activity, spend or ROAS.'}
