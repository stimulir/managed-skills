# Organic discovery brief, approval and library

The same skill serves a company, brand, product, creator, founder or entrepreneur. Do not hardcode a pilot's name, audience or sales goal. Derive context from user-supplied website/social sources, then present observed/inferred/unknown findings with sources and confidence. A CTA suggests a possible goal; it does not confirm the user's priority. Preserve explicit user values. Distinguish intended audience from observed engagement and unknown distribution from verified organic reach.

Before paid trend collection, present the proposed audience, goal, categories, industries, brand/creator segments, query branches, platforms, date window, maximum posts/pages and maximum cost for user approval. Material edits invalidate approval. Approval to research identity is not approval to execute a new trend search, spend on generation, or publish. Track approval against an immutable brief/plan revision and make refresh authorization explicit.

## Taxonomy and ranking

Keep independent dimensions: category (e.g. education), industry (e.g. software), segment (e.g. solo founders explaining technical concepts), publisher (`creator|brand|unknown`), platform, format, distribution (`organic|paid|unknown`). Category/segment fit is usually an inference and should include its basis. Do not label all brand posts ads or assume creator posts are unpromoted.

Treg is the data route for this organic workflow. A separate Meta Ad Library request belongs to `competitor-ad-research` and its available AdRadar connector, following that skill's instructions and access requirements. Do not mix ad longevity or version counts into organic performance rankings. Availability in a different host does not grant this run access.

Use topic/task keyword branches, hashtags and seed accounts. Post-filter provider results by the requested time/platform; search is incomplete and ranking is not date order. Instagram keyword indexes may omit very recent posts. Do not claim coverage of all trends. Retrieve known-post details to fill missing metrics and track watched candidates. Use only declared methods, parameters and prices from current catalog inspection.

Rank relevance to the user's audience/goal separately from external attention: comparable creator baseline, actual fresh growth and recurrence across independent accounts. The helper calculates creator multiples only for an evidenced comparable median with at least three distinct other posts and matching metric definitions. That minimum is a display safeguard, not statistical proof. Keep sample size/window visible. `with_baselines` derives a display baseline from collected older posts by the same creator/format/platform/provider/definition, with age between one and two times the candidate age and receipts within 24 hours (candidate must be at least 48 hours old). It requires three peers, uses at most twenty, and exposes the full comparison window; sparse evidence yields no multiple. A repeated cached record is not a new growth observation; underlying observed time must advance. Provider/definition changes are not comparable. Negative count corrections are flagged rather than interpreted as declining views.

## Executable helper

`helpers/library.py` supplies canonical URL validation, normalized card validation/merging, conservative performance calculations, plan validation and a bounded Treg read-only GET/POST adapter. It uses only Python's standard library. The local Agentic Frame studio imports this helper directly; deployed managed runs can use it with their own durable run directory and explicitly selected `TREG_TOKEN` binding. It is separate from the six-stage audience-research helper.

`collect_plan(plan, run_dir)` executes exact inspected read-only GET/POST requests serially. It reserves the maximum cost before each call, caps each call at the gateway, records only safe receipt headers, retains raw evidence, and refuses reuse of an attempted run directory. Unknown responses/costs stop the run. No retry or credential discovery occurs. Use the host's single-writer lock; the studio provides one. This helper is not an isolation boundary against arbitrary code with the same filesystem/token access.

The plan contains `audience`, `goal`, string arrays `categories`, `industries`, `segments`, `keywords`, `platforms`, inclusive UTC `date_range` (`YYYY-MM-DD/YYYY-MM-DD`), `max_posts` (1–500), `budget_micro_usd` and `requests` (0–100). Empty requests can be a draft, never an executable search. Each request has actual `endpoint`, `method: GET|POST`, `read_only: true`, `catalog_checked_at`, `catalog_evidence`, `query`, `max_cost_micro_usd`, `items_path`, `fields`, and `metric_definition`. `fields` maps normalized keys to provider dot paths; optional `|unix` / `|milliseconds` converts epoch timestamps. No credentials, scripts or provider HTML belong in the plan. No opaque pagination cursor is guessed. Supported social POST reads require `body` and the exact catalog `capability`; the collector rechecks the live catalog before execution. No write endpoints are allowed.

## Gallery projection

Keep the existing `trend-report.json` contract for research interchange. For a studio, project it to `{schema_version: 1, posts: [...]}`. This is an additional presentation artifact, not a replacement report. Every card has:

```json
{
  "url": "https://www.tiktok.com/@creator/video/1234567890123456789",
  "creator": "@creator",
  "title": "A concise description of the hook",
  "thumbnail": "",
  "published_at": null,
  "format": "screen recording",
  "category": "Education",
  "industry": "Software",
  "segment": "Independent educators",
  "publisher": "creator",
  "distribution": "unknown",
  "fit": "Inferred relevance to the approved audience and goal; explain why.",
  "pattern": "Transferable structure, without copying the footage or identity.",
  "evidence": ["durable raw receipt or source reference"],
  "snapshots": [],
  "baseline": null
}
```

The URL above is a schema placeholder, not a real example or trend. Canonical Instagram `/p/` or `/reel/` and TikTok `/@handle/video/` or `/photo/` URLs are accepted; IDs derive from platform and post identifier. Each snapshot has `provider`, timezone-aware `retrieved_at`, nullable `observed_at`, `definition`, `metrics` (`views`, `likes`, `comments`, `shares`, `saves`, each nonnegative number or null), `evidence`, optional safe `cache` fields. Unknown provider observation time stays null even when gateway cache/receipt time exists. Normalize epoch publication times before import. Never reuse publication time as observation time.

Optional `baseline` contains `method: median`, `n`, unique `post_ids` excluding the candidate, numeric `value`, `definition`, `window` and `evidence`. Only use a median actually computed from collected comparable posts. Do not convert a vendor's opaque “54×” badge into a fabricated baseline sample.

The gallery must use escaped text, original canonical links and user-initiated official embeds with a fallback link. Thumbnails may expire. No arbitrary provider embed HTML, downloaded reference-media rehosting, or browser credentials. External embeds are third-party requests; show the destination before loading. Selection exports preserve post/evidence IDs, inferred fit, original creative proposal and proof/CTA requirements for the consuming production skill.

Primary references checked 2026-12-01: [Treg protocol](https://treg.to/llms.txt), [Treg Instagram catalog](https://treg.to/catalog/instagram), [TikTok catalog](https://treg.to/catalog/tiktok), [TikTok embed player](https://developers.tiktok.com/docs/en/embed-player), [ScrapeCreators Instagram search coverage](https://docs.scrapecreators.com/v2/instagram/reels/search/). Re-inspect schemas and pricing before real execution.

Optional account-size evidence: `creator_followers` is a nonnegative number with `creator_observed_at` (timezone-aware provider observation) and `creator_evidence` (actual source/receipt). The adapter may map `creator_followers` and `creator_observed_at`; it attaches the actual receipt. Without a profile observation time it omits the count and reports a gap. Replays preserve newer profile evidence. Do not infer follower counts from post views.

Content breakdowns live in the studio's separate validated `analyses` map, never in metric snapshots. Route media inspection through Agentic Frame video-audio-analysis and daily-content. Shared format keys are inferred classifications; counts of supported references and distinct creators do not establish causal performance.


## Extended Discovery sources (0.4.0)

Discovery accepts canonical Instagram/TikTok posts, X/Twitter status links, LinkedIn activity links, YouTube watch/shorts/live/short links, and GitHub repository/code links. IDs remain stable across supported social aliases. `original_url` retains the supplied original; canonical `url` and `id` drive deduplication. Existing Instagram/TikTok IDs are unchanged. GitHub anchors such as `#L827` are retained and identify code evidence, never an observed video sequence.

Additional public sites use an explicit `source_kind: "web"` with an optional `source_label` (e.g. Product changelog). Direct video/HLS references use `source_kind: "media"` and a nonempty `media` array. The helper derives `source_kind` for known platforms (`social_post`, `video`, `code`). This is an extensible evidence contract, not a promise of a scraper/player for every host.

Every reference retains nonempty string `evidence` references, nullable publication time, snapshots, and optional `gaps` (strings). Optional `provenance` is an array of `{url, checked_at, note}`: public HTTPS source, timezone-aware timestamp of the check, and a precise statement of what was inspected. Distinguish reported historical behavior, sampled browser playback, manifest access, full playback, and current production verification. Never synthesize transcripts or timestamps from source code, titles or descriptions.

Optional `media` entries are `{type:"video|hls|image", url, evidence:["receipt or source"], checked_at, verification:"unverified|manifest_checked|playback_verified", note}`. They can accompany a social/code/web reference to express evidenced media relationships. A manifest HTTP 200 is `manifest_checked`, not `playback_verified`. For direct media references this metadata is required; a bare URL must not be guessed to be a playable MP4. Do not include signed private URLs, credentials or arbitrary embed HTML.

The helper validates public HTTPS syntax, rejects credentials, custom ports, IP literals and local/reserved hostnames, and never resolves/fetches/proxies these URLs. Generic sites require explicit source kind. This does not prove DNS/redirect safety or media availability. The UI only offers fixed official embeds for Instagram/TikTok/YouTube; other sources use original links or explicitly supplied typed media. Playback is user-initiated. HLS requires browser-native support; otherwise use the stated original-link/local-clip fallback. No HLS library, replacement scraper, arbitrary iframe, download proxy or paid extraction is installed.

Snapshots additionally retain `reposts`, `stars` and `forks`, with the same dated provider/evidence requirements. Repository stars/forks are never video views. Code/web/direct-media sources do not receive creator-view multiples, velocity or social cohort rankings; their raw metric observations remain evidence. Missing metrics stay null. Refresh merges provenance, media and evidence while preserving saved membership and newer follower observations.

Search plans may name `instagram`, `tiktok`, `x`, `linkedin`, `youtube`, `github`, `web`, `media`. This extends the existing bounded catalog-inspected Treg GET adapter, not provider access. Actual endpoint availability/schema/pricing must still be inspected before an approved run. For generic or media records map `source_kind` and structured `media`/`provenance` only when supplied by an inspected source; do not invent constant mappings or playback status. Unknown publication dates are still excluded from date-bounded collection with an explicit gap; supplied evidence can be imported without a publication date.

## Raw evidence and POST reads (0.6.0)

A request may use `response_mode: evidence`, `fields: {}`, and `purpose: profile_samples|discovery|conversation_context`. `items_path` must name an inspected array/object in the provider response. Raw records are preserved in bounded receipts and returned as collection_evidence descriptors; they are not automatically ranked social cards. The consumer reads the receipt, respects review_limit and date_range, checks authorship and extracts canonical post links. Unknown dates remain unknown. Preserve quoted/reposted authors separately from the requested account's writing.

POST reads require an exact catalog capability in the supported social read family (user posts/profile/replies, search posts, post comments/detail, video comments/detail), a JSON body, declared fields and current schema evidence. The live catalog must agree on ID, method, capability, kind and fields before calling. No publishing, following, messaging or arbitrary POST proxy is supported. Cost reservations cover the whole call; HTTP 202, routed incomplete results and upstream failure flags are reconciliation gaps, never complete or no_data.
