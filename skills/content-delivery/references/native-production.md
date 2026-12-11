# Native production routes

Use `helpers/execution.py` for all integrated takes. Legacy calls without `provider` remain Treg. Never substitute a provider, model, account, or text-only request after approval.

## Dreamina

Restore/install the official CLI using the installed `dreamina-canvas-cli` skill. Use its authentication flow (`auth login`, then `auth wait`), briefing, account and current canvas. Create a canvas only when needed; provide its returned web link. Inspect the selected model and mode with the installed CLI. No login through Treg.

A call contains `id`, `shot_id`, `provider:"dreamina"`, `canvas_id` (explicit UUID), `media_type:"image"|"video"`, `max_credits` (integer), and `body` with the inspected canonical `model`, complete `prompt`, `mode`, `ratio`, `resolution`, optional `duration`, `quality`, `background`, `count:1`, and `references`.

For image conditioning use `references:["studio-ref:ID"]` plus `reference_bindings:[{reference_id:"ID",body_path:"references",index:0}]`. The caller supplies hash-checked, reviewed local files to `submit_take` in place of Treg reference URLs. The adapter uploads actual bytes, passes typed resource references, and retains the original submit ID. It does not host these images on Treg. Use `i2i` for image references; choose video `m2v` or `first_last_frame` only from actual model capabilities. A character sheet is not a first frame. The plan has a separate `budget_credits` total; do not convert credits into invented USD prices. Keep `budget_micro_usd:0` for Dreamina-only plans.

Studio approval includes exact plan, project revision and reference reviews. CLI server credit gates still apply. When awaiting confirmation, inspect the original operation and preserve its node/submit IDs; obtain any missing explicit ceiling approval and resume that saved node per Dreamina's skill. Never create a replacement to recover a timeout. Reconcile observes the same operation and downloads positive successful resources. Empty resources are not completion. Only public identities and bounded diagnostics are retained; no tokens, signed resource URLs or raw provider receipts.

## Stimulir

`provider:"stimulir"` uses the installed Python CLI's released SDK and `inference_api_key()` context. Active CLI login can mint a temporary scoped key and revoke it afterward; no manual key extraction or saved-key fallback on a failed login. Use CLI 0.2.163 or newer with this auth helper.

The currently integrated image gateway is **text-to-image only** for enabled GPT-image and Gemini-image models. Call fields: `id`, `shot_id`, `provider`, `body:{model,prompt,...supported model options}`, `max_cost_micro_usd`, `cost_enforcement:"estimate_only"`. Inspect current model availability and pricing first. This allowance is a reviewed estimate, not an upstream-enforced cap. One image per take; the native SDK returns bytes, cached locally with SHA-256. The adapter rechecks the live enabled-model catalog before generation.

FLUX model-family reference capability does not mean an enabled image-input deployment exists. The current gateway does not accept FLUX or reference-image fields; these plans are rejected before submission. Do not drop image inputs or pretend an offline feasibility test is a deployed route. Enable a separate verified native adapter only after its actual schema, readiness, image-input semantics and local artifact contract are tested. Native Stimulir audio/video remains available through existing media-generate/voice skills and their deployment-specific contracts, not this image gateway.

## Recovery and output

Every take reserves durable state before a write. Unknown Stimulir requests are not automatically retried; inspect provider evidence. If the helper finished while its caller was interrupted, reconciliation reads its saved local receipt. Dreamina retains the same canvas and submit ID. Local outputs must stay inside the take directory and match their hashes before Studio serves them. Continuity review and final editing remain required. Generation does not authorize publication.
