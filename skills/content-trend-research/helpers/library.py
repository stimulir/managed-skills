"""Provider-neutral organic library and bounded read-only Treg collection (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qs
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False))
    temporary.replace(path)


def instant(value):
    date = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if date.tzinfo is None:
        raise ValueError('Timestamp needs a timezone')
    return date


def number(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError('Metric must be a nonnegative number or null')
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError('Metric must be a nonnegative number or null') from None
    if not math.isfinite(value) or value < 0:
        raise ValueError('Metric must be a nonnegative number or null')
    return value


PLATFORMS = {'instagram', 'tiktok', 'x', 'linkedin', 'youtube', 'github', 'web', 'media'}
METRICS = ('views', 'likes', 'comments', 'shares', 'saves', 'bookmarks', 'reposts', 'stars', 'forks')


def public_https(url):
    """Syntax validation only: never resolves, fetches, redirects or proxies a URL."""
    if not isinstance(url, str) or len(url) > 8192 or any(ord(c) < 33 for c in url) or '\\' in url:
        raise ValueError('Expected a public HTTPS URL')
    p = urlsplit(url)
    host = (p.hostname or '').lower().rstrip('.')
    if p.scheme != 'https' or p.username is not None or p.password is not None or p.port not in (None, 443):
        raise ValueError('Expected public HTTPS without credentials or custom port')
    if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*', host):
        raise ValueError('Public DNS hostname required; IP and single-label addresses are not supported')
    if host.endswith(('.localhost', '.local', '.internal', '.lan', '.test', '.invalid', '.example')):
        raise ValueError('Local or reserved host is not supported')
    return url


def source_url(url, source_kind=None):
    public_https(url)
    p = urlsplit(url)
    host = p.hostname.lower().rstrip('.')
    if host in ('www.tiktok.com', 'tiktok.com'):
        m = re.fullmatch(r'/@([\w.-]+)/(video|photo)/(\d+)/?', p.path)
        if m: return 'tiktok', m[3], f'https://www.tiktok.com/@{m[1]}/{m[2]}/{m[3]}'
    elif host in ('www.instagram.com', 'instagram.com'):
        m = re.fullmatch(r'/(p|reel|reels)/([\w-]+)/?', p.path)
        if m: return 'instagram', m[2], f'https://www.instagram.com/{"reel" if m[1] == "reels" else m[1]}/{m[2]}/'
    elif host in ('x.com', 'www.x.com', 'twitter.com', 'www.twitter.com', 'mobile.twitter.com'):
        m = re.fullmatch(r'/(?:[\w]+|i/web)/status/(\d+)(?:/(?:video|photo)/\d+)?/?', p.path)
        if m: return 'x', m[1], f'https://x.com/i/web/status/{m[1]}'
    elif host in ('www.linkedin.com', 'linkedin.com'):
        m = re.fullmatch(r'/posts/[^/]*-activity-(\d+)-[^/]+/?', p.path) or re.fullmatch(r'/feed/update/urn:li:activity:(\d+)/?', p.path)
        if m: return 'linkedin', m[1], f'https://www.linkedin.com/feed/update/urn:li:activity:{m[1]}/'
        m = re.fullmatch(r'/feed/update/urn:li:(ugcPost|share):(\d+)/?', p.path)
        if m: return 'linkedin', f'{m[1]}-{m[2]}', f'https://www.linkedin.com/feed/update/urn:li:{m[1]}:{m[2]}/'
    elif host in ('www.youtube.com', 'youtube.com', 'm.youtube.com', 'youtu.be'):
        ident = p.path.strip('/') if host == 'youtu.be' else parse_qs(p.query).get('v', [''])[0] if p.path == '/watch' else p.path.rstrip('/').split('/')[-1] if re.fullmatch(r'/(shorts|live|embed)/[A-Za-z0-9_-]{11}/?', p.path) else ''
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', ident): return 'youtube', ident, f'https://www.youtube.com/watch?v={ident}'
    elif host == 'github.com':
        if re.fullmatch(r'/[\w.-]+/[\w.-]+(?:/[^\s]*)?/?', p.path):
            canonical = urlunsplit(('https', 'github.com', p.path.rstrip('/'), p.query, p.fragment))
            return 'github', digest(canonical)[:32], canonical
    else:
        # Additional sources are explicit evidence records, never arbitrary embed HTML.
        if source_kind in ('web', 'media'):
            canonical = urlunsplit(('https', host, p.path or '/', p.query, p.fragment))
            return source_kind, digest(canonical)[:32], canonical
    raise ValueError('Unsupported source URL; use a canonical post/video/code URL or an explicit web/media reference')


def text_refs(value, label):
    if not isinstance(value, list) or not value or len(value) > 100 or any(not isinstance(v, str) or not v.strip() or len(v) > 8192 for v in value):
        raise ValueError(label + ' requires nonempty evidence strings')
    return value


def validate_media(items):
    if not isinstance(items, list) or len(items) > 20: raise ValueError('At most 20 media references')
    result = []
    for item in items:
        if not isinstance(item, dict) or item.get('type') not in ('video', 'hls', 'image'):
            raise ValueError('Media type must be video, hls or image')
        public_https(item.get('url'))
        text_refs(item.get('evidence'), 'Media')
        instant(item.get('checked_at', ''))
        if item.get('verification', 'unverified') not in ('unverified', 'manifest_checked', 'playback_verified'):
            raise ValueError('Invalid media verification')
        if not isinstance(item.get('note', ''), str): raise ValueError('Media note must be text')
        result.append({k:item[k] for k in ('type','url','evidence','checked_at','verification','note') if k in item})
    return result


def validate_post(row):
    if not isinstance(row, dict): raise ValueError('Reference must be an object')
    platform, post_id, url = source_url(row['url'], row.get('source_kind'))
    out = dict(row, id=f'{platform}:{post_id}', platform=platform, url=url)
    original = row.get('original_url') or row['url']
    op, oi, _ = source_url(original, row.get('source_kind'))
    if (op, oi) != (platform, post_id): raise ValueError('Original URL must identify the same reference')
    out['original_url'] = original
    out['source_kind'] = {'github':'code','youtube':'video','media':'media','web':'web'}.get(platform, 'social_post')
    out['source_label'] = str(row.get('source_label') or platform)[:100]
    out['evidence'] = text_refs(row.get('evidence'), 'Reference')
    provenance = row.get('provenance', [])
    if not isinstance(provenance, list) or len(provenance) > 100: raise ValueError('Invalid provenance')
    out['provenance'] = []
    for entry in provenance:
        if not isinstance(entry, dict) or not isinstance(entry.get('note'), str): raise ValueError('Provenance requires a note')
        public_https(entry.get('url')); instant(entry.get('checked_at', ''))
        out['provenance'].append({k:entry[k] for k in ('url','checked_at','note')})
    out['media'] = validate_media(row.get('media', []))
    if platform == 'media' and not out['media']:
        raise ValueError('Direct media reference requires explicit media type, evidence and checked_at')
    out['gaps'] = row.get('gaps', [])
    if not isinstance(out['gaps'], list) or any(not isinstance(g, str) for g in out['gaps']): raise ValueError('Gaps must be strings')
    for field in ('creator', 'title', 'format', 'category', 'industry', 'segment', 'fit', 'pattern'):
        out[field] = str(row.get(field) or '')[:5000]
    out['distribution'] = row.get('distribution') or 'unknown'
    if out['distribution'] not in ('organic', 'paid', 'unknown'):
        raise ValueError('distribution must be organic, paid or unknown')
    out['publisher'] = row.get('publisher') or 'unknown'
    if out['publisher'] not in ('brand', 'creator', 'unknown'):
        raise ValueError('publisher must be brand, creator or unknown')
    out['thumbnail'] = str(row.get('thumbnail') or '')
    if out['thumbnail']: public_https(out['thumbnail'])
    if row.get('published_at'):
        instant(row['published_at'])
    out['creator_followers'] = number(row.get('creator_followers'))
    if out['creator_followers'] is not None:
        if not row.get('creator_evidence') or not row.get('creator_observed_at'):
            raise ValueError('Follower count requires source evidence and observation time')
        instant(row['creator_observed_at'])
    out['snapshots'] = []
    for snap in row.get('snapshots', []):
        stamp = snap.get('observed_at')
        if stamp:
            instant(stamp)
        instant(snap['retrieved_at'])
        if stamp and instant(stamp) > instant(snap['retrieved_at']):
            raise ValueError('Observation cannot be later than receipt time')
        if not snap.get('provider') or not snap.get('evidence'):
            raise ValueError('Snapshots require provider and evidence references')
        metrics = {k: number(snap.get('metrics', {}).get(k)) for k in METRICS}
        out['snapshots'].append(dict(snap, metrics=metrics))
    baseline = row.get('baseline')
    if baseline:
        if baseline.get('method') != 'median' or type(baseline.get('n')) is not int or baseline['n'] < 3:
            raise ValueError('Baseline needs a median from at least 3 comparable posts')
        if len(set(baseline.get('post_ids', []))) != baseline['n'] or out['id'] in baseline['post_ids']:
            raise ValueError('Baseline IDs must be unique, exclude candidate, and match sample size')
        if not baseline.get('evidence') or not baseline.get('definition') or not baseline.get('window'):
            raise ValueError('Baseline requires evidence, metric definition and comparison window')
        baseline = dict(baseline, value=number(baseline['value']))
    out['baseline'] = baseline
    return out


def performance(post):
    snaps = sorted(post['snapshots'], key=lambda s: instant(s['retrieved_at']))
    latest = snaps[-1] if snaps else {}
    views = latest.get('metrics', {}).get('views')
    if post.get('source_kind') in ('code','web','media'): views = None
    base = post.get('baseline') or {}
    multiple = None
    if views is not None and base.get('value') and base.get('definition') == latest.get('definition'):
        multiple = views / base['value']
    fresh = {}
    for s in snaps:
        if s.get('observed_at') and s.get('definition') and s['metrics'].get('views') is not None:
            fresh[(s['provider'], s['definition'], s['observed_at'])] = s
    candidates = sorted(fresh.values(), key=lambda s: instant(s['observed_at']))
    velocity, interval, caveat = None, None, 'Two comparable fresh observations required'
    if len(candidates) >= 2 and post.get('source_kind') not in ('code','web','media'):
        b = candidates[-1]
        a = next((s for s in reversed(candidates[:-1]) if s['provider'] == b['provider'] and s['definition'] == b['definition']), None)
        if a:
            hours = (instant(b['observed_at']) - instant(a['observed_at'])).total_seconds() / 3600
            delta = b['metrics']['views'] - a['metrics']['views']
            if hours > 0 and delta >= 0:
                velocity, interval, caveat = delta / hours, [a['observed_at'], b['observed_at']], ''
            elif delta < 0:
                caveat = 'Provider count correction; growth not calculated'
    return {'views': views, 'multiple': multiple, 'views_per_hour': velocity, 'interval': interval, 'caveat': caveat}


def merge_posts(existing, incoming):
    indexed = {p['id']: p for p in existing}
    for value in incoming:
        p = validate_post(value)
        old = indexed.get(p['id'])
        if old:
            snapshots = {digest(s): s for s in old['snapshots'] + p['snapshots']}
            p['snapshots'] = list(snapshots.values())
            p['baseline'] = p.get('baseline') or old.get('baseline')
            for key in ('evidence','provenance','media','gaps'):
                p[key] = list({digest(v):v for v in old.get(key, []) + p.get(key, [])}.values())
            if not value.get('original_url'): p['original_url'] = old.get('original_url') or old['url']
            p['thumbnail'] = p['thumbnail'] or old.get('thumbnail', '')
            p['saved'] = old.get('saved', False)
            if old.get('creator_followers') is not None and (p.get('creator_followers') is None or instant(old['creator_observed_at']) > instant(p['creator_observed_at'])):
                for key in ('creator_followers','creator_observed_at','creator_evidence'):
                    p[key] = old[key]
            for key in ('fit', 'pattern', 'category', 'industry', 'segment', 'format'):
                p[key] = p[key] or old.get(key, '')
        indexed[p['id']] = p
    return list(indexed.values())


def with_baselines(posts):
    """Derive conservative baselines only from collected comparable peer observations.

    Peers are older posts by the same creator, same format/platform/provider/metric,
    age within 1–2x the candidate, and receipts within 24h. Young posts (<48h) wait.
    This is an observational comparison, never a prediction or causal claim.
    """
    result = []
    for post in posts:
        p = dict(post)
        result.append(p)
        if p.get('source_kind') in ('code','web','media') or p.get('baseline') or not p.get('creator') or not p.get('format') or not p.get('published_at') or not p['snapshots']:
            continue
        latest = max(p['snapshots'], key=lambda s: instant(s['retrieved_at']))
        reference = instant(latest['retrieved_at'])
        age = (reference - instant(p['published_at'])).total_seconds()
        if age < 172800 or not latest.get('definition') or latest['metrics'].get('views') is None:
            continue
        peers = []
        for other in posts:
            if other['id'] == p['id'] or any(other.get(k) != p.get(k) for k in ('creator', 'platform', 'format')):
                continue
            if other.get('distribution') == 'paid' or not other.get('published_at') or not other['snapshots']:
                continue
            s = max(other['snapshots'], key=lambda s: instant(s['retrieved_at']))
            peer_age = (reference - instant(other['published_at'])).total_seconds()
            if age <= peer_age <= 2 * age and abs((instant(s['retrieved_at']) - reference).total_seconds()) <= 86400:
                if s['provider'] == latest['provider'] and s.get('definition') == latest['definition'] and s['metrics'].get('views') is not None:
                    peers.append((other, s))
        peers.sort(key=lambda pair: instant(pair[0]['published_at']), reverse=True)
        peers = peers[:20]
        if len(peers) >= 3:
            p['baseline'] = {'method': 'median', 'n': len(peers), 'value': statistics.median(s['metrics']['views'] for _, s in peers),
                'post_ids': [other['id'] for other, _ in peers], 'definition': latest['definition'],
                'window': f'Older same-format posts, age {age/86400:.1f}–{2*age/86400:.1f} days at {reference.isoformat()}; receipts within 24h, underlying freshness may be unknown',
                'evidence': [s['evidence'] for _, s in peers]}
    return result


def field(value, path):
    path, _, transform = path.partition('|')
    for part in path.split('.') if path else []:
        if isinstance(value, list) and part.isdigit():
            value = value[int(part)] if int(part) < len(value) else None
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            return None
    if value is not None and transform:
        if transform not in ('unix', 'milliseconds'):
            raise ValueError('Unknown field transform')
        return datetime.fromtimestamp(float(value) / (1000 if transform == 'milliseconds' else 1), timezone.utc).isoformat()
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def treg(path, query, headers=None, *, method="GET", body=None):
    token = os.environ.get('TREG_TOKEN', '').strip()
    if not token:
        raise ValueError('TREG_TOKEN is not configured on the server')
    request = Request('https://treg.to' + path + ('?' + urlencode(query, doseq=True) if query else ''),
                      headers={'X-Treg-Token': token, 'Accept': 'application/json', 'Content-Type': 'application/json', **(headers or {})},
                      method=method, data=json.dumps(body, allow_nan=False).encode() if body is not None else None)
    try:
        with build_opener(NoRedirect()).open(request, timeout=40) as response:
            raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError('Treg response exceeds size limit')
            return json.loads(raw), {**{k.lower(): v for k, v in response.headers.items()}, 'http_status': str(response.status)}
    except HTTPError as exc:
        status=exc.code;exc.close()
        hint="; check Treg balance" if status==402 else ""
        raise ValueError(f"Treg request failed (HTTP {status}){hint}; reconcile call history before retrying") from None
    except Exception as exc:
        # No upstream response bodies, request headers or credentials in UI errors.
        raise ValueError(f'Treg request failed ({type(exc).__name__}); reconcile receipt before retrying') from None



def safe_capability(value):
    # Semantic reads only; an arbitrary POST marked read_only by a caller is not enough.
    return isinstance(value,str) and any(value == platform + '.' + operation
        for platform in PLATFORMS - {'web','media','github'}
        for operation in ('user.posts','user.profile','user.replies','search.posts','post.comments','post.detail','video.comments','video.detail'))


def reject_secrets(value):
    if isinstance(value,dict):
        for key,item in value.items():
            if not isinstance(key,str) or re.search(r'token|authorization|api.?key|secret',key,re.I):
                raise ValueError('Credentials must not be stored in a plan')
            reject_secrets(item)
    elif isinstance(value,list):
        for item in value: reject_secrets(item)


def verify_read_catalog(request, catalog):
    endpoint=catalog.get('endpoint',{})
    if (endpoint.get('id') != request['endpoint'] or endpoint.get('method') != request['method']
        or endpoint.get('capability') != request['capability'] or not safe_capability(endpoint.get('capability'))
        or endpoint.get('kind') not in ('data','routed') or endpoint.get('platform_eligible') is False):
        raise ValueError('Live catalog does not confirm this read-only request')
    contract=endpoint.get('input',{})
    for name, values, schema in [('body',request.get('body',{}),contract.get('body',{})),
                                ('query',request.get('query',{}),contract.get('queryParams',{}))]:
        if not isinstance(schema,dict) or any(k not in schema for k in values):
            raise ValueError('Request fields do not match current catalog '+name)
        if any(rule.get('required') and key not in values for key,rule in schema.items()):
            raise ValueError('Missing required catalog '+name+' field')
    identities=catalog.get('routing',{}).get('contract',{}).get('identity',[])
    if identities and not any(all(request['body'].get(k) for k in group) for group in identities):
        raise ValueError('Missing routed identity fields')


def validate_plan(plan):
    for key in ('audience', 'goal', 'categories', 'industries', 'segments', 'keywords', 'platforms', 'date_range'):
        if not plan.get(key):
            raise ValueError(f'Search plan requires {key}')
    if not isinstance(plan['platforms'], list) or any(not isinstance(v, str) or v not in PLATFORMS for v in plan['platforms']):
        raise ValueError('Unsupported discovery source in platforms')
    for key in ('categories', 'industries', 'segments', 'keywords', 'platforms'):
        if not isinstance(plan[key], list) or any(not isinstance(x, str) or not x.strip() for x in plan[key]):
            raise ValueError(f'{key} must be a nonempty array of strings')
    try:
        start, end = plan['date_range'].split('/')
        start_date, end_date = datetime.strptime(start, '%Y-%m-%d'), datetime.strptime(end, '%Y-%m-%d')
        if start_date > end_date:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise ValueError('date_range must be an ordered YYYY-MM-DD/YYYY-MM-DD UTC window') from None
    if type(plan.get('max_posts')) is not int or not 1 <= plan['max_posts'] <= 500:
        raise ValueError('max_posts must be between 1 and 500')
    if type(plan.get('budget_micro_usd')) is not int or plan['budget_micro_usd'] < 0:
        raise ValueError('Set a nonnegative search budget in micro-USD')
    requests = plan.get('requests', [])
    if not isinstance(requests, list) or len(requests) > 100:
        raise ValueError('Plan allows at most 100 explicit requests')
    for r in requests:
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+', r.get('endpoint', '')):
            raise ValueError('Invalid Treg endpoint ID')
        if r.get('method') not in ('GET', 'POST') or r.get('read_only') is not True:
            raise ValueError('Studio adapter supports reviewed read-only GET/POST endpoints only')
        if r['method'] == 'POST' and (not isinstance(r.get('body'), dict) or not safe_capability(r.get('capability', ''))):
            raise ValueError('POST requires a body and a supported read-only social capability')
        if r['method'] == 'GET' and r.get('body') is not None:
            raise ValueError('GET cannot carry a body')
        if r.get('purpose', 'discovery') not in ('discovery', 'profile_samples', 'conversation_context'):
            raise ValueError('Unknown collection purpose')
        if r.get('response_mode', 'posts') not in ('posts', 'evidence'):
            raise ValueError('Unknown response mode')
        if not r.get('catalog_checked_at') or not r.get('catalog_evidence'):
            raise ValueError('Inspect current catalog schema and price before proposing a request')
        instant(r['catalog_checked_at'])
        if not isinstance(r.get('query'), dict) or not isinstance(r.get('fields', {}), dict) or (r.get('response_mode', 'posts') == 'posts' and 'url' not in r.get('fields', {})):
            raise ValueError('Request requires query and inspected response field mappings including url')
        if any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9_.]*(?:\|(?:unix|milliseconds))?', v) for v in r.get('fields', {}).values()):
            raise ValueError('Field mappings must be dotted paths with optional epoch conversion')
        if type(r.get('max_cost_micro_usd')) is not int or r['max_cost_micro_usd'] < 0:
            raise ValueError('Each request needs a nonnegative cost ceiling')
        reject_secrets(r['query'])
        reject_secrets(r.get('body', {}))
        if len(json.dumps(r, allow_nan=False)) > 50000: raise ValueError('Request exceeds size limit')
    if sum(r['max_cost_micro_usd'] for r in requests) > plan['budget_micro_usd']:
        raise ValueError('Request ceilings exceed approved budget')
    return plan


def collect_plan(plan, run_dir, request_fn=treg):
    """Serial, immutable per-run reservations. Never automatically replay an uncertain call."""
    validate_plan(plan)
    root = Path(run_dir)
    root.mkdir(parents=True, exist_ok=True)
    posts, gaps, costs, reserved, evidence_records = [], [], 0, 0, []
    start, end = plan['date_range'].split('/')
    if not plan['requests']:
        raise ValueError('No executable requests. Have the agent inspect Treg and prepare the plan first.')
    for index, r in enumerate(plan['requests']):
        receipt_path = root / f'call-{index}.json'
        reservation = root / f'reservation-{index}.json'
        if reservation.exists():
            raise ValueError('Run already attempted; reconcile before a new approval and run')
        atomic(reservation, {'request': r, 'reserved_micro_usd': r['max_cost_micro_usd'], 'at': now()})
        reserved += r['max_cost_micro_usd']
        try:
            call_headers = {'X-Treg-Route-Max-Cost': str(r['max_cost_micro_usd'] / 1_000_000),
                            'Idempotency-Key': digest([root.name, index, r])}
            if r['method'] == 'POST':
                catalog, _ = request_fn('/catalog/endpoints/' + r['endpoint'], {})
                verify_read_catalog(r, catalog)
                atomic(root / f'catalog-{index}.json', catalog)
                data, headers = request_fn('/call/' + r['endpoint'], r['query'], call_headers, method='POST', body=r['body'])
            else:
                data, headers = request_fn('/call/' + r['endpoint'], r['query'], call_headers)
            cost = headers.get('x-treg-cost-micro')
            safe = {k: v for k, v in headers.items() if k in ('x-treg-cost-micro', 'x-treg-call-id', 'x-treg-cache', 'x-treg-fetched-at', 'x-treg-age', 'x-treg-served-by', 'x-treg-result-state', 'x-treg-upstream-failed', 'http_status')}
            receipt = {'data': data, 'headers': safe, 'retrieved_at': now(), 'endpoint': r['endpoint']}
            atomic(receipt_path, receipt)
            if cost is None or not str(cost).isdigit() or int(cost) > r['max_cost_micro_usd']:
                raise ValueError('Missing or excessive cost receipt; run stopped for reconciliation')
            costs += int(cost)
            routing = data.get('_treg', {}) if isinstance(data, dict) else {}
            if headers.get('http_status') == '202' or routing.get('_outcome', routing.get('outcome')) == 'pending':
                raise ValueError('Pending provider operation; reconcile before retrying')
            if headers.get('x-treg-upstream-failed') or routing.get('incomplete') or routing.get('_incomplete'):
                raise ValueError('Provider response is incomplete or failed; inspect receipt')
            if isinstance(data, dict) and (data.get('success') is False or data.get('error')):
                raise ValueError('Provider returned an error; not an empty result')
            partial_miss = (routing.get('outcome') == 'miss' and any(
                attempt.get('outcome') in ('rejected','error','failed') or
                (isinstance(attempt.get('status'),int) and attempt['status'] >= 400)
                for attempt in routing.get('tried',[]) if isinstance(attempt,dict)))
            if partial_miss:
                gaps.append(f'call-{index}: routed miss includes provider failures; returned emptiness does not establish absence')
            rows = field(data, r.get('items_path', ''))
            if isinstance(rows, dict):
                rows = [rows]
            if not isinstance(rows, list):
                raise ValueError('Response does not match inspected items_path')
            if r.get('response_mode') == 'evidence':
                # Provider-native records stay raw. They are NOT normalized/ranked posts.
                evidence_records.append({'id':digest([str(receipt_path), r]), 'receipt':str(receipt_path),
                    'endpoint':r['endpoint'], 'purpose':r.get('purpose','discovery'),
                    'request':{'query':r['query'], 'body':r.get('body')},
                    'items_path':r.get('items_path',''), 'row_count':len(rows),
                    'review_limit':plan['max_posts'], 'date_range':plan['date_range'],
                    'retrieved_at':receipt['retrieved_at'], 'scope_status':'requires_content_review' if rows else 'empty_partial' if partial_miss else 'empty'})
                continue
            for item in rows:
                mapped = {k: field(item, v) for k, v in r['fields'].items()}
                if not mapped.get('url'):
                    gaps.append(f'call-{index}: record has no canonical URL')
                    continue
                try:
                    observation = mapped.pop('observed_at', None)
                    # Gateway receipt/cache time alone is NOT a provider observation time.
                    metrics = {k: mapped.pop(k, None) for k in METRICS}
                    mapped.update(evidence=[str(receipt_path)], snapshots=[{
                        'provider': r['endpoint'], 'retrieved_at': receipt['retrieved_at'],
                        'observed_at': observation, 'definition': r.get('metric_definition', ''),
                        'metrics': metrics, 'cache': safe, 'evidence': str(receipt_path),
                    }])
                    if mapped.get('creator_followers') is not None:
                        if mapped.get('creator_observed_at'):
                            mapped['creator_evidence'] = str(receipt_path)
                        else:
                            mapped.pop('creator_followers')
                            gaps.append(f'call-{index}: follower count omitted because its observation time is unknown')
                    p = validate_post(mapped)
                    published = p.get('published_at')
                    if not published:
                        gaps.append(f'call-{index}: post excluded because publication date is unknown')
                    elif not start <= instant(published).astimezone(timezone.utc).date().isoformat() <= end:
                        continue
                    elif p['platform'] in plan['platforms'] and p['distribution'] != 'paid':
                        posts.append(p)
                except (ValueError, TypeError, KeyError) as exc:
                    gaps.append(f'call-{index}: record excluded: {exc}')
            if len({p['id'] for p in posts}) >= plan['max_posts']:
                break
        except Exception as exc:
            gaps.append(str(exc))
            break
    unique = merge_posts([], posts)[:plan['max_posts']]
    has_data = bool(unique) or any(e['row_count'] for e in evidence_records)
    return {'posts': unique, 'collection_evidence': evidence_records, 'gaps': gaps, 'cost_micro_usd': costs, 'reserved_micro_usd': reserved,
            'status': 'partial' if gaps and has_data else 'blocked' if gaps else 'complete' if has_data else 'no_data'}


def validate_discovery_policy(policy):
    """Optional experiment thresholds. Unknown evidence never passes a threshold."""
    allowed={'max_followers','min_views','min_views_per_follower','min_bookmarks_per_view','min_saves_per_view','min_bookmarks_per_like','max_age_days'}
    if not isinstance(policy,dict) or set(policy)-allowed:raise ValueError('Unknown discovery threshold')
    result={k:number(v) for k,v in policy.items() if v is not None}
    if any(result.get(k,0)>1 for k in ('min_bookmarks_per_view','min_saves_per_view')):raise ValueError('Save/bookmark rate must be between zero and one')
    return result


def practical_signals(post, policy=None, at=None):
    policy=validate_discovery_policy(policy or {})
    latest=max(post.get('snapshots',[]),key=lambda s:instant(s['retrieved_at']),default={})
    m=latest.get('metrics',{});views=performance(post)['views'];followers=post.get('creator_followers')
    ratio=lambda a,b: a/b if a is not None and b is not None and b>0 else None
    values={'followers':followers,'views':views,'bookmarks':m.get('bookmarks'),'saves':m.get('saves'),
        'views_per_follower':ratio(views,followers),'bookmarks_per_view':ratio(m.get('bookmarks'),views),
        'saves_per_view':ratio(m.get('saves'),views),'bookmarks_per_like':ratio(m.get('bookmarks'),m.get('likes')),
        'age_days':max(0,(instant(at or now())-instant(post['published_at'])).total_seconds()/86400) if post.get('published_at') else None}
    checks={k:'unknown' if values[k[4:]] is None else 'pass' if (values[k[4:]]<=v if k.startswith('max_') else values[k[4:]]>=v) else 'fail' for k,v in policy.items()}
    return dict(values,checks=checks,match='fail' if 'fail' in checks.values() else 'unknown' if 'unknown' in checks.values() else 'pass' if checks else 'not_filtered',
        metric_definition=latest.get('definition'),retrieved_at=latest.get('retrieved_at'),follower_observed_at=post.get('creator_observed_at'),
        caveat='Views/followers is exposure relative to observed account size, not follower growth or creator-baseline performance. Saves and bookmarks remain distinct; missing metrics are unknown. Threshold matches do not establish audience fit or causation.')
