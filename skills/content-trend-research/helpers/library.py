"""Provider-neutral organic library and bounded Treg GET collection (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener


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


def source_url(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Expected a canonical HTTPS social post URL')
    if p.hostname in ('www.tiktok.com', 'tiktok.com'):
        m = re.fullmatch(r'/@([\w.-]+)/(video|photo)/(\d+)/?', p.path)
        if m:
            return 'tiktok', m[3], f'https://www.tiktok.com/@{m[1]}/{m[2]}/{m[3]}'
    if p.hostname in ('www.instagram.com', 'instagram.com'):
        m = re.fullmatch(r'/(p|reel|reels)/([\w-]+)/?', p.path)
        if m:
            return 'instagram', m[2], f'https://www.instagram.com/{"reel" if m[1] == "reels" else m[1]}/{m[2]}/'
    raise ValueError('Only canonical TikTok and Instagram post links are supported')


def validate_post(row):
    platform, post_id, url = source_url(row['url'])
    out = dict(row, id=f'{platform}:{post_id}', platform=platform, url=url)
    for field in ('creator', 'title', 'format', 'category', 'industry', 'segment', 'fit', 'pattern'):
        out[field] = str(row.get(field) or '')[:5000]
    out['distribution'] = row.get('distribution') or 'unknown'
    if out['distribution'] not in ('organic', 'paid', 'unknown'):
        raise ValueError('distribution must be organic, paid or unknown')
    out['publisher'] = row.get('publisher') or 'unknown'
    if out['publisher'] not in ('brand', 'creator', 'unknown'):
        raise ValueError('publisher must be brand, creator or unknown')
    out['thumbnail'] = str(row.get('thumbnail') or '')
    if out['thumbnail'] and urlsplit(out['thumbnail']).scheme != 'https':
        raise ValueError('Thumbnail must be HTTPS')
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
        metrics = {k: number(snap.get('metrics', {}).get(k)) for k in ('views', 'likes', 'comments', 'shares', 'saves')}
        out['snapshots'].append(dict(snap, metrics=metrics))
    out['evidence'] = row.get('evidence', [])
    if not isinstance(out['evidence'], list) or not out['evidence']:
        raise ValueError('Post requires evidence references')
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
    if len(candidates) >= 2:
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
        if p.get('baseline') or not p.get('creator') or not p.get('format') or not p.get('published_at') or not p['snapshots']:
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


def treg(path, query, headers=None):
    token = os.environ.get('TREG_TOKEN', '').strip()
    if not token:
        raise ValueError('TREG_TOKEN is not configured on the server')
    request = Request('https://treg.to' + path + ('?' + urlencode(query, doseq=True) if query else ''),
                      headers={'X-Treg-Token': token, 'Accept': 'application/json', **(headers or {})})
    try:
        with build_opener(NoRedirect()).open(request, timeout=40) as response:
            raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError('Treg response exceeds size limit')
            return json.loads(raw), {k.lower(): v for k, v in response.headers.items()}
    except Exception as exc:
        # No upstream response bodies, request headers or credentials in UI errors.
        raise ValueError(f'Treg request failed ({type(exc).__name__}); reconcile receipt before retrying') from None


def validate_plan(plan):
    for key in ('audience', 'goal', 'categories', 'industries', 'segments', 'keywords', 'platforms', 'date_range'):
        if not plan.get(key):
            raise ValueError(f'Search plan requires {key}')
    if not set(plan['platforms']) <= {'instagram', 'tiktok'}:
        raise ValueError('Only Instagram and TikTok are supported')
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
        if r.get('method') != 'GET' or r.get('read_only') is not True:
            raise ValueError('Studio adapter supports reviewed read-only GET endpoints only')
        if not r.get('catalog_checked_at') or not r.get('catalog_evidence'):
            raise ValueError('Inspect current catalog schema and price before proposing a request')
        instant(r['catalog_checked_at'])
        if not isinstance(r.get('query'), dict) or not isinstance(r.get('fields'), dict) or 'url' not in r['fields']:
            raise ValueError('Request requires query and inspected response field mappings including url')
        if any(not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9_.]*(?:\|(?:unix|milliseconds))?', v) for v in r['fields'].values()):
            raise ValueError('Field mappings must be dotted paths with optional epoch conversion')
        if type(r.get('max_cost_micro_usd')) is not int or r['max_cost_micro_usd'] < 0:
            raise ValueError('Each request needs a nonnegative cost ceiling')
        if any(re.search(r'token|authorization|api.?key|secret', k, re.I) for k in r['query']):
            raise ValueError('Credentials must not be stored in a plan')
    if sum(r['max_cost_micro_usd'] for r in requests) > plan['budget_micro_usd']:
        raise ValueError('Request ceilings exceed approved budget')
    return plan


def collect_plan(plan, run_dir, request_fn=treg):
    """Serial, immutable per-run reservations. Never automatically replay an uncertain call."""
    validate_plan(plan)
    root = Path(run_dir)
    root.mkdir(parents=True, exist_ok=True)
    posts, gaps, costs, reserved = [], [], 0, 0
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
            data, headers = request_fn('/call/' + r['endpoint'], r['query'], {
                'X-Treg-Route-Max-Cost': str(r['max_cost_micro_usd'] / 1_000_000),
                'Idempotency-Key': digest([root.name, index, r]),
            })
            cost = headers.get('x-treg-cost-micro')
            safe = {k: v for k, v in headers.items() if k in ('x-treg-cost-micro', 'x-treg-call-id', 'x-treg-cache', 'x-treg-fetched-at', 'x-treg-age')}
            receipt = {'data': data, 'headers': safe, 'retrieved_at': now(), 'endpoint': r['endpoint']}
            atomic(receipt_path, receipt)
            if cost is None or not str(cost).isdigit() or int(cost) > r['max_cost_micro_usd']:
                raise ValueError('Missing or excessive cost receipt; run stopped for reconciliation')
            costs += int(cost)
            if isinstance(data, dict) and (data.get('success') is False or data.get('error')):
                raise ValueError('Provider returned an error; not an empty result')
            rows = field(data, r.get('items_path', ''))
            if isinstance(rows, dict):
                rows = [rows]
            if not isinstance(rows, list):
                raise ValueError('Response does not match inspected items_path')
            for item in rows:
                mapped = {k: field(item, v) for k, v in r['fields'].items()}
                if not mapped.get('url'):
                    gaps.append(f'call-{index}: record has no canonical URL')
                    continue
                try:
                    observation = mapped.pop('observed_at', None)
                    # Gateway receipt/cache time alone is NOT a provider observation time.
                    metrics = {k: mapped.pop(k, None) for k in ('views', 'likes', 'comments', 'shares', 'saves')}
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
    return {'posts': unique, 'gaps': gaps, 'cost_micro_usd': costs, 'reserved_micro_usd': reserved,
            'status': 'partial' if gaps and unique else 'blocked' if gaps else 'complete' if unique else 'no_data'}
