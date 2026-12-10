---
name: experiment-feedback
description: Join owned campaign and activation outcomes to avatar and creative hypotheses.
metadata:
  category: managed
---

# Experiment Feedback Analysis

Require owned results and the experiment-to-avatar-to-creative mapping. Do not substitute competitor engagement or synthetic population responses. For each rate provide experiment_id, avatar_id, creative_id, metric, window_start, window_end, numerator, denominator and evidence_id. Preserve attribution window, sample sizes and selection caveats; observational differences are not causal lift. Metric rows use nonnegative numerator <= positive denominator; monetary totals can be additional fields, not rate denominators. Label evidence from owned reports observed, set `ownership: owned` on those evidence rows, and cite the source dashboard/report URL. This ownership declaration must be backed by the supplied account/report context; the validator cannot independently verify ownership. Use valid ISO dates (YYYY-MM-DD) for both window boundaries or timezone-aware ISO timestamps for both. End must follow start; a single calendar date is allowed for a daily report. With no account access, mapping or results, return blocked with the exact missing input and retain useful prior research.

## Managed execution

This package uses environment-bound credentials and no human CLI session. It is usable alone with supplied evidence. For live collection in the six-stage deployment, explicitly select `audience-research` plus all six stage skills; selecting this skill never imports siblings automatically. Use the coordinator's bounded Treg helper only when that package is installed and deployment policy authorizes the endpoint and spend. Read raw provider responses before normalizing: HTTP success does not prove provider success. No direct OpenSEO API integration is implied.

## Artifact contract

Write one JSON object with `schema_version: 1`, `stage: experiment-feedback`, `status: complete|no_data|blocked`, `evidence: []`, and `claims: []`. Each evidence row has `id`, `text`, `kind: observed|inferred|synthetic`, `source_url` (HTTP(S), no credentials), and timezone-aware `retrieved_at`. Each claim has `text`, `kind` and nonempty `evidence_ids`. Claims must reference evidence in this artifact. Use unique stable IDs; preserve imported IDs verbatim. An observed claim requires observed evidence; synthetic sources require synthetic claims. Cite only actually retrieved material. Evidence validation cannot prove a quote is truthful; compare it to its raw source.

`complete` requires nonempty evidence and claims. Use `no_data` only for a completed search with no evidence, with empty arrays and a `reason`. Missing authorization, secrets, inputs or provider failure is `blocked` with a `reason`; it must not look like a successful empty search. Never fabricate a plausible report to fill missing data.

Validate with `python3 helpers/evidence.py /absolute/path/stage.json` from this package directory. The helper is standalone and uses only the standard library. Write output only to the task-provided artifact path. Sandbox files are not durable by themselves: hand them to the runtime's artifact persistence mechanism before ending the attempt. The coordinator commits validated stage artifacts and exports the final result.

## Creator and organic growth experiments

Support a person or brand with an experiment-to-content mapping instead of forcing an avatar or paid creative. For this mode use `experiment_id`, `draft_id` (or owned post ID), optional `opportunity_id`, account, platform, distribution (`organic|paid|unknown`), window and source. Keep the existing campaign artifact validator unchanged; persist creator results as a separate growth report or the Studio growth outcome ledger.

Record counts (impressions, profile visits, follows, clicks, conversions) separately from rates; a net follower change may be negative and is not a conversion rate. Missing measures remain unknown. Rates require a positive denominator with explicit definition and numerator no larger than denominator. Evidence must be an owned report/export with account and reporting window. Do not attribute an account-level follower increase to one reply without source support. Distinguish association, platform attribution and experimental evidence; no causal lift from before/after comparisons alone.

Compare matching windows and account scope, separating paid exposure. Return the hypothesis, observations, uncertainty and one next test. Never project guaranteed follower growth. In Studio use `growth_outcome` with the installed growth contract; its count/rate metrics are nonnegative, so signed net changes remain in the separately sourced report.

## Practical-content comparisons across brands

Join variants by campaign ID while retaining publishing brand, subject brand, account, platform and draft/post IDs. Compare practical resources with other formats on similar topics and matched windows within a platform; log differences in exposure, topic, timing and paid distribution. A two-week pilot is an optional experiment window, not an automatic scheduler or sufficient sample guarantee. Record owned saves/bookmarks, profile visits, follows, qualified conversations, destination visits and conversions only when supplied/accessible. Keep these as separate counts/rates with explicit denominators and definitions. Do not add rates across platforms or attribute company sales to a founder post without supported attribution. Account-level changes stay account-level. Return what was observed, confidence limits and one next test; no causal inference from bookmark/viral correlations.

For visual-content experiments, retain the saved caption revision and visual
manifest/hash alongside the draft and brand/account IDs. Compare rendered format,
reader task and source coverage; do not aggregate changed assets as the same
creative version. Missing saves, profile visits and conversions stay unknown.

For a Content Studio analytics view, use sibling `analytics-dashboard/helpers/social.py` to normalize sourced observations and compare exact account/platform/distribution windows. Public post lifetime counts are samples, not private account reporting. Keep profile review in Analytics & Growth and visual/caption review in Production. Recommend experiments from supported metrics; unknown conversion data must not become a zero or a causal claim.

When using the calendar/delivery workflow, join the provider's verified remote post ID to the creative revision, selected takes and campaign. Use calendar follow-up tasks to prepare 24-hour/7-day reporting plans under existing authorization; a scheduled follow-up is not evidence that reporting access exists. Record generation and distribution cost separately from business outcomes, including unresolved charges.
