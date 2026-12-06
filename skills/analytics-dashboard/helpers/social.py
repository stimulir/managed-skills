"""Evidence-backed social dashboard records and calculations; no connector assumptions."""
import copy
import hashlib
import json
import math
import statistics
from datetime import datetime, timezone, timedelta, date
from urllib.parse import urlsplit

METRICS={'followers','views','impressions','likes','saves','bookmarks','profile_visits','follows','clicks','conversions'}

def stamp(v):
    if not isinstance(v,str):raise ValueError('Timestamp required')
    d=datetime.fromisoformat(v.replace('Z','+00:00'))
    if d.tzinfo is None:raise ValueError('Timezone required')
    return v

def text(v,name):
    if not isinstance(v,str) or not v.strip() or len(v)>4000:raise ValueError('Invalid '+name)
    return v.strip()

def validate(row):
    if not isinstance(row,dict):raise ValueError('Expected analytics observation')
    out={k:text(row.get(k),k) for k in ('account','platform','source','definition','evidence','source_url')}
    u=urlsplit(out['source_url'])
    if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Public HTTPS source URL required')
    for k,choices in {'scope':('account','post'),'source_kind':('public','owned_report'),'distribution':('organic','paid','unknown'),'period':('snapshot','window','lifetime')}.items():
        if row.get(k) not in choices:raise ValueError('Invalid '+k)
        out[k]=row[k]
    out['collected_at']=stamp(row.get('collected_at'));out['observed_at']=stamp(row['observed_at']) if row.get('observed_at') else None
    out['resource_id']=text(row.get('resource_id'),'resource ID')
    out['published_at']=stamp(row['published_at']) if row.get('published_at') else None
    out['window_start']=row.get('window_start');out['window_end']=row.get('window_end')
    if out['period']=='window':
        a=stamp(out['window_start']);b=stamp(out['window_end'])
        if datetime.fromisoformat(a.replace('Z','+00:00'))>=datetime.fromisoformat(b.replace('Z','+00:00')):raise ValueError('Invalid reporting window')
    elif out['window_start'] or out['window_end']:raise ValueError('Only window records have reporting bounds')
    m=row.get('metrics')
    if not isinstance(m,dict) or not m or set(m)-METRICS:raise ValueError('Unknown or missing metrics')
    for key,v in m.items():
        if v is not None and (type(v) not in (float,int) or not math.isfinite(v) or v<0):raise ValueError('Metrics must be finite nonnegative numbers or null')
    out['metrics']=m.copy()
    # Stable source observation identity: replay cannot double count it.
    out['id']=hashlib.sha256(json.dumps(out,sort_keys=True).encode()).hexdigest()
    return out

def merge(existing,rows):
    if not isinstance(rows,list) or len(rows)>1000:raise ValueError('Import at most 1000 observations')
    incoming=[validate(r) for r in rows]
    merged={r['id']:r for r in existing};merged.update({r['id']:r for r in incoming})
    if len(merged)>20000:raise ValueError('Export observations before adding more')
    return list(merged.values())

def ratio(a,b,scale=1):return a/b*scale if a is not None and b is not None and b>0 else None

def dashboard(rows,account,platform,start,end,distribution='unknown',save_metric='bookmarks',reach_threshold=20,save_threshold=1):
    a=date.fromisoformat(start);b=date.fromisoformat(end)
    if a>b:raise ValueError('Start must precede end')
    if distribution not in ('organic','paid','unknown') or save_metric not in ('saves','bookmarks'):raise ValueError('Invalid analytics filter')
    if any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in (reach_threshold,save_threshold)):raise ValueError('Thresholds must be positive finite numbers')
    def day(v):return datetime.fromisoformat(v.replace('Z','+00:00')).astimezone(timezone.utc).date().isoformat()
    scoped=[r for r in rows if r['account']==account and r['platform']==platform and r['distribution']==distribution]
    captures=[r for r in scoped if start<=day(r['collected_at'])<=end]
    profiles=[r for r in captures if r['scope']=='account' and r['period']=='snapshot']
    instant=lambda r:datetime.fromisoformat(r['collected_at'].replace('Z','+00:00'))
    profiles.sort(key=instant)
    start_dt=datetime.combine(a,datetime.min.time(),timezone.utc);end_dt=datetime.combine(b+timedelta(days=1),datetime.min.time(),timezone.utc)
    reports=[r for r in scoped if r['scope']=='account' and r['period']=='window' and r['source_kind']=='owned_report' and datetime.fromisoformat(r['window_start'].replace('Z','+00:00'))==start_dt and end_dt-timedelta(seconds=1)<=datetime.fromisoformat(r['window_end'].replace('Z','+00:00'))<=end_dt]
    report=max(reports,key=instant,default=None)
    # Never add overlapping reports or mix public counts with private-window denominators.
    m=report['metrics'] if report else {}
    latest={}
    for r in scoped:
        if r['scope']=='post' and r['period']=='lifetime' and r['published_at'] and start<=day(r['published_at'])<=end:
            old=latest.get(r['resource_id'])
            if old is None or instant(r)>instant(old):latest[r['resource_id']]=r
    posts=list(latest.values());points=[]
    for r in posts:
        v=r['metrics'];followers=v.get('followers');denominator_evidence=r['evidence']
        if followers is None:
            near=[p for p in profiles if p['metrics'].get('followers') is not None and abs((datetime.fromisoformat(p['collected_at'].replace('Z','+00:00'))-datetime.fromisoformat(r['collected_at'].replace('Z','+00:00'))).total_seconds())<=86400]
            if near:
                closest=min(near,key=lambda p:abs((datetime.fromisoformat(p['collected_at'].replace('Z','+00:00'))-datetime.fromisoformat(r['collected_at'].replace('Z','+00:00'))).total_seconds()))
                followers=closest['metrics']['followers'];denominator_evidence=closest['evidence']
        x=ratio(v.get('views'),followers);y=ratio(v.get(save_metric),v.get('likes'))
        points.append({'denominator_evidence':denominator_evidence,'id':r['resource_id'],'url':r['source_url'],'x':x,'y':y,'views':v.get('views'),'saved':v.get(save_metric),'evidence':r['evidence'],'collected_at':r['collected_at'],
            'quadrant':None if x is None or y is None else ('Reach + saves' if x>=reach_threshold and y>=save_threshold else 'Useful; test the opening' if y>=save_threshold else 'Reach; inspect usefulness' if x>=reach_threshold else 'Below selected thresholds')})
    views=[r['metrics']['views'] for r in posts if r['metrics'].get('views') is not None]
    sample_metrics={k:sum(r['metrics'][k] for r in posts) if posts and all(r['metrics'].get(k) is not None for r in posts) else None for k in ('views','likes','saves','bookmarks')}
    follower_rows=[r for r in profiles if r['metrics'].get('followers') is not None]
    return {'sample_metrics':sample_metrics,'sample_save_like_ratio':ratio(sample_metrics.get(save_metric),sample_metrics.get('likes')),'followers':follower_rows[-1]['metrics']['followers'] if follower_rows else None,
        'follower_captures':[{'at':r['collected_at'],'value':r['metrics']['followers'],'evidence':r['evidence'],'observed_at':r['observed_at']} for r in follower_rows],
        'metrics':{k:m.get(k) for k in METRICS},'report':report,'median_post_views':statistics.median(views) if views else None,
        'median_view_count':len(views),'post_count':len(posts),'points':points,'excluded_undated_posts':sum(r['scope']=='post' and not r['published_at'] for r in scoped),
        'follows_per_10k_views':ratio(m.get('follows'),m.get('views'),10000),
        'profile_to_follow':ratio(m.get('follows'),m.get('profile_visits')) if report and m.get('follows') is not None and m.get('profile_visits') is not None and m['follows']<=m['profile_visits'] else None,
        'save_like_ratio':ratio(m.get(save_metric),m.get('likes')),
        'sources':list({r['id']:r for r in captures+posts+([report] if report else [])}.values()),'scope':{'account':account,'platform':platform,'start':start,'end':end,'distribution':distribution,'save_metric':save_metric},
        'caveat':'Public capture time is not provider observation time. Follows / views is a diagnostic ratio, not causal attribution. Views use a follower capture within 24h when the post lacks its own denominator. Views / captured followers is not growth or creator-baseline uplift. Missing metrics remain unknown.'}


def validate_collection(plan,lib):
    lib.validate_plan(plan)
    for r in plan['requests']:
        if not lib.safe_capability(r.get('capability')):raise ValueError('Analytics collection requires a supported public read capability')
        if r.get('response_mode')!='evidence':raise ValueError('Analytics requests must preserve raw evidence')
        meta=r.get('analytics',{})
        for k in ('account','platform','source_url','definition'):text(meta.get(k),k)
        if meta['platform']!=r['capability'].split('.')[0]:raise ValueError('Platform and capability differ')
        if meta.get('scope') not in ('account','post'):raise ValueError('Choose account or post scope')
        if meta.get('distribution') not in ('organic','paid','unknown'):raise ValueError('Declare distribution')
        if not set(r.get('fields',{})) & METRICS:raise ValueError('Map at least one metric from inspected provider output')
    return plan


def collect(plan,root,lib,request_fn=None):
    request_fn=request_fn or lib.treg
    validate_collection(plan,lib)
    # Recheck every GET as well as POST before any collection call.
    for r in plan['requests']:
        catalog,_=request_fn('/catalog/endpoints/'+r['endpoint'],{})
        lib.verify_read_catalog(r,catalog)
    result=lib.collect_plan(plan,root,request_fn=request_fn)
    observations=[]
    for i,r in enumerate(plan['requests']):
        receipt_path=root/f'call-{i}.json'
        record=next((e for e in result.get('collection_evidence',[]) if e['receipt']==str(receipt_path)),None)
        if not record:continue
        receipt=json.loads(receipt_path.read_text());rows=lib.field(receipt['data'],r.get('items_path',''))
        if isinstance(rows,dict):rows=[rows]
        for raw in rows[:plan['max_posts']]:
            values={k:lib.field(raw,v) for k,v in r['fields'].items()};meta=r['analytics']
            # Identity comes from the response, not only from the requested handle.
            identity=values.get('account')
            if not isinstance(identity,str) or identity.lstrip('@').casefold()!=meta['account'].lstrip('@').casefold():
                result['gaps'].append('Returned account identity does not match analytics scope');continue
            metrics={k:lib.number(values[k]) for k in METRICS if values.get(k) is not None}
            for key in ('published_at','observed_at'):
                if values.get(key):
                    try:stamp(values[key])
                    except ValueError:
                        try:values[key]=datetime.strptime(values[key],'%a %b %d %H:%M:%S %z %Y').isoformat()
                        except (ValueError,TypeError):values[key]=None
            if not metrics:continue
            try:
                observations.append(validate(dict(meta,metrics=metrics,resource_id=values.get('resource_id') or meta['account'],
                    source=r['endpoint'],source_kind='public',evidence=str(receipt_path),
                    source_url=values.get('source_url') or meta['source_url'],collected_at=receipt['retrieved_at'],
                    observed_at=values.get('observed_at'),published_at=values.get('published_at'),
                    period='snapshot' if meta['scope']=='account' else 'lifetime')))
            except ValueError as exc:result['gaps'].append(str(exc))
    result['observations']=observations
    if result['gaps']:result['status']='partial' if observations else 'blocked'
    return result
