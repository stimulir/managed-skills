---
name: content-delivery
description: Execute approved AI media generation and scheduled social publishing through inspected Treg providers, preserving task IDs, costs, exact content revisions and verified delivery receipts.
metadata:
  category: managed
---

# Content delivery

Use Treg's current catalog and actual connected accounts. Keep research, generation and publishing capabilities separate. Do not reuse the read-only content-trend-research collector for mutations. `helpers/execution.py` provides durable generation submission/polling, bounded public-media download and a Postiz scheduling adapter; the caller must enforce authorization, brand isolation and exact revision checks. It is not an independently running scheduler.

## Generation

Inspect native model input, price and async contract. Plan `{budget_micro_usd,calls:[{id,shot_id,endpoint,catalog,body,max_cost_micro_usd,result_path?}]}`. `catalog` is the inspected current endpoint response. All take ceilings fit the total. Supply all price-driving dimensions; unknown/unbounded pricing must not be treated as free. The adapter validates the catalog contract again before sending and rejects changes. Generation approval is for the selected request/creative revision, not arbitrary future models or assets.

`submit_take` writes a reservation before the provider call, preserving task ID, response, charged/reserved amounts and call ID when available. Never automatically resubmit a reservation after interruption or timeout; inspect Treg call history and reconcile. `poll_take` only reads the catalogued task route. A completed task without a downloadable media URL is not a completed production artifact. `download_media` pins public DNS, rejects private addresses and writes bounded local files before URLs expire. Missing task/result access remains pending/unknown, not an invented success. Studio saves every take and invokes existing editing skills after selection.

Use media-generate or Dreamina directly when their installed skill and actual authorization fit a route not supported by this adapter. Preserve the same model/prompt/asset lineage and task receipts. Do not hardcode the playbook's named model or install an uninspected third-party skill merely because a document suggests it.

## Reference image binding

Use `helpers/references.py` with the caller's reviewed brand-local library. Calls may include `reference_bindings:[{reference_id,body_path,index}]`; the native body array slot must contain exactly `studio-ref:ID`. The catalog must declare the destination as an image/reference string array. `resolve` substitutes approved public HTTPS URLs into a copy; it does not modify the saved plan. `submit_take(...,reference_urls=...)` records the resolved `wire_body` before the provider call. Preserve source hashes, reviews, resolved requests, provider task IDs and receipts together. A planned binding is not proof of successful submission.

`host_image` uses Treg CLI to host authorized image bytes and returns only a public URL and conservative expiry; upload tokens are discarded. The caller must check file hash, review and plan approval before hosting and regenerate a hosted URL after expiry. Reference upload is part of the approved generation scope. Never upload unrelated private assets or use local filesystem paths as provider URLs.

Verify the native conditioning semantics as well as field types. Some routes interpret one or two images as first/last frames, not identity references. Do not send a multi-view sheet as a starting frame unless that is deliberately the requested output. Use documented reference mode or generate and inspect separate shot keyframes with an existing image skill. Do not add guessed native parameters. Track received-image evidence separately from the visual continuity judgment. Unsupported schemas require a supported skill handoff, never silently text-only generation.

## Scheduling and publication

Postiz support is through its Treg catalog routes, using an existing connected Postiz workspace. This does not eliminate the provider's own plan, quota or account permissions. Inspect actual channels and per-channel settings before making a payload; platform names alone do not establish publish access. Source contracts: https://docs.postiz.com/public-api/posts/create and https://docs.postiz.com/public-api/posts/list.

Keep one durable submission per destination and intended slot. Validate the exact caption revision, media hashes, voice approval, account and time before publishing. Use a stable local fingerprint and remote queue inspection for duplicate prevention. Postiz may not support arbitrary idempotency headers; do not claim it does. Retain its returned postId and integration. An uncertain response stops resubmission until reconciliation; missing remote evidence never becomes success.

Upload only authorized final media. Studio's current route hosts local media through Treg CLI (30 MB/file limit), imports the public URL into Postiz, and preserves upload receipts. Provider processing errors remain visible; do not silently switch accounts, change media, or expand permissions. Do not upload source archives, reference packs or private assets as a side effect of a text-only approval.

`Postiz.queue` and `Postiz.match` reconcile by integration and remote ID; caller additionally verifies intended date. Only provider QUEUE means scheduled. PUBLISHED plus releaseURL means published. Cancelled local triggers do not cancel the remote queue. Account-specific failures must not cause successful destinations to post twice.

The Studio actions, durable calendar and approval protocol live in Agentic Frame `daily-content/references/calendar-production.md`. Outside Studio, use the same helper contracts with the harness's persistent state and actual scheduler. Forward verified post IDs to analytics-dashboard/experiment-feedback; no posting receipt establishes reach or sales.

## Sound and generation handoffs

A finished video that calls for sound must include the intended audio, not only silent generated shots. Use existing production and media skills to obtain and mix narration, music or effects. Preserve model identity, script/prompt, receipts and audio provenance with the editable package, then verify the exported audio stream and report actual listening/transcription/level checks separately. Intentional silence must match the brief. Stimulir CLI login, direct gateway keys and native media deployment credentials are distinct access routes; diagnose the failed route before reporting Stimulir unavailable or changing providers.

## Alternate generation routes

Treg generation and direct Dreamina Canvas use different accounts, credentials, pricing and native schemas, even for Seedance/ByteDance model families. Stimulir can provide reference-conditioned image models such as FLUX Klein when the selected deployment exposes image-plus-text generation. Discover each route's actual model, conditioning semantics and readiness; keep references, source hashes and output provenance across stages. A text-only helper's limitation is not a model-family limitation.

The automatic `helpers/execution.py` adapter supports Treg, Dreamina image/video with reviewed image inputs, and the Stimulir text-image gateway. Read [native production](references/native-production.md) for exact contracts, authentication, credit/USD separation and recovery. Stimulir FLUX reference generation requires a separately verified deployed route and is rejected by the current image gateway. Reconcile pending work on its original route before considering an alternative. Keep generation and posting permissions separate.
