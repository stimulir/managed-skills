# Thumbnail caching and known-post refresh

Signed social CDN links expire. Keep original URLs and receipt provenance; store successfully fetched images in a durable task/brand cache, not in distributed skills. Cache reads are free and offline. Never infer deletion from an expired image.

`python3 helpers/previews.py library.json --cache /absolute/output/previews` caches supplied URLs without paid calls. With authorized collection, add `--refresh --run-dir /absolute/output/unique-run --per-post-micro 50000` to try supplied URLs and then one Treg known-post detail call per unavailable reference. The input is a normalized `{posts:[...]}` library. Scope the input to the approved posts first. The ceiling is per post (micro-USD); total maximum is count times ceiling. TREG_TOKEN must already be available through the host's authorized connection. Never store credentials in input artifacts.

The adapter checks the live routed post/video-detail catalog contract, uses the original post URL, and reads explicit cover/image fields from normalized output or provider raw data. Provider schemas may change: unsupported fields yield an unavailable preview rather than an invented URL. It supports public HTTPS JPEG, PNG, WebP and GIF images up to 5 MB, pins validated public DNS addresses and rechecks redirects. It never caches SVG/HTML, fetches private addresses, or follows arbitrary URLs from captions.

Each paid attempt has a reservation, catalog snapshot, receipt and cost. Do not replay uncertain/timeout calls automatically; reconcile with Treg call results first. A fresh metadata response may still contain an expired URL; preserve the failure and use the original post link. Unsupported organic detail capabilities and paid ads remain explicit gaps; paid-ad metadata belongs to the AdRadar workflow.

Keep `manifest.json` and image files together. The manifest records source URL, receipt and cache time. Refresh changes preview state only: no inferred transcript, media rights, engagement change, voice approval or publication. Agentic Frame adds optional brand-scoped serving and UI controls.
