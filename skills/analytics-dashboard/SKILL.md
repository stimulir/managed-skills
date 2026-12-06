---
name: analytics-dashboard
description: Design and build an evidence-backed analytics dashboard from an inspected data source and approved read-only query access.
metadata:
  category: managed
---

# Analytics Dashboard

Adapted from the MIT-licensed [Graphed analytics-dashboard skill](https://github.com/graphed-inc/marketing-skills/tree/main/skills/analytics-dashboard) for a Stimulir managed sandbox. Build a dashboard only for an actual destination supplied by the task. The Graphed CLI, warehouse, SDK, and templates are not Stimulir runtime tools; do not call or import them.

## Inputs

Require a business question or metric, destination repository or artifact format, and one of:

- a supplied schema and bounded rows/export; or
- an attached, authorized read-only data tool whose catalog and query contract you can inspect.

Metricool MCP is a suitable source for connected social, website, and ad-account reporting when its granted tools expose the requested metric and dimensions. OpenSEO can supply SEO, Search Console, and connected Analytics evidence for a search-focused dashboard. Inspect the actual project/brand, account connections, tool schema, reporting period, and freshness before choosing either source. A source's dashboard UI is not proof that the managed harness can query it.

Check the selected project and tenant scope before querying. Never infer a schema from a connector name. If source or metric is ambiguous, list the real available choices and ask once. If no schema or data access is available, return `blocked` with the exact missing input; do not invent dashboard values.

## Workflow

1. Inspect the destination's existing app, chart library, styles, tests, and data access conventions before editing. Use the harness's native browser for a rendered UI when available, or a configured browser-use path in a sandbox without native browsing. Browser access helps inspect the interface; metrics still come from a granted data tool or export. Do not copy a Graphed or Next.js template into an unrelated app.
2. Inspect source tables, column names, types, units, date timezone, freshness, and row-level permissions. Use only permitted read-only queries. Bound row count and date range. Do not write SQL until schema is known; parameterize user values using the actual data tool contract.
3. Select one primary metric and define its numerator, denominator, aggregation, source columns, and filter. Treat counts and sums differently. Label unavailable comparison periods or missing dates rather than filling them with fabricated zeros.
4. Build the smallest dashboard that answers the question. For a dated source, include a changeable date range and at least two useful views of the metric. For a source without dates, use a breakdown and state that a time series is unavailable. Show source and freshness beside the result. Follow the destination's existing component and theme rules.
5. Verify totals against a direct aggregate query or supplied fixture. Exercise empty, loading, error, and unauthorized states. Check that changing the date range changes the query and displayed data.

## Managed execution and output

Use only attached host tools or explicitly selected Vault bindings. A human CLI login and `@graphed-inc/sdk` are not available in the Stimulir sandbox. Do not install a provider CLI or bypass connector grants. Store any generated code, query definitions, and a short provenance manifest in the task-provided durable artifact location. Sandbox paths alone are not durable.

Return `complete`, `needs_input`, or `blocked`; include the source identifier, exact table/columns, metric definition, date bounds, timezone, freshness, query/tool identifiers, and verification result. Never claim a live dashboard was deployed when only an artifact or draft was produced. Do not deploy or publish without the task's authorization.

## Organic growth view

For creator or brand growth, join owned outcomes to stable experiment, draft/post and opportunity IDs. Display counts and rates separately with account, platform, distribution, attribution basis, window, definition and evidence source. Do not combine incompatible windows, account totals and post totals, or paid and organic exposure. Missing data is unknown, never zero. Account-level follows do not prove that a particular reply caused them. Use experiment-feedback for the interpretation and next test; the dashboard presents the observed evidence. A local Studio outcome ledger can be supplied evidence, but is not itself proof of a live Metricool connection.

## Content Studio social analytics adapter

The reusable `helpers/social.py` module supplies `validate`, atomic `merge`, `dashboard`, `validate_collection` and `collect`. It works across brands and platforms without an assumed connector. Source metric meanings must be inspected; do not fabricate provider fields or infer private access from public data.

Observation contract: account, platform, source, definition, evidence and HTTPS source_url; scope (`account`/`post`), source_kind (`public`/`owned_report`), distribution (`organic`/`paid`/`unknown`), period (`snapshot`/`window`/`lifetime`), resource_id, timezone-aware collected_at; optional observed_at and published_at. Window records require window_start/window_end. Metrics may contain followers, views, impressions, likes, saves, bookmarks, profile_visits, follows, clicks, conversions as finite nonnegative values or null. Preserve metric definitions and durable receipt/export evidence. Unknown provider observation time remains null.

Dashboard filters exact account/platform/distribution and UTC dates. It uses follower snapshots captured in range, latest lifetime metrics for posts published in range, and the latest owned report matching the exact selected window. It never adds overlapping reports. Sample totals require complete metric coverage; medians disclose the dated sample. Views/followers may use a same-account capture within 24 hours, with denominator provenance; this is neither follower growth nor uplift against creator baseline. Saves/likes and follows/10K views are diagnostic ratios. Profile follows/visits is an association, not attribution. Configurable thresholds classify post quality; missing denominators remain unknown.

For live public evidence, use existing Treg and content-trend-research skills. `collect` consumes their validated evidence-mode plan, rechecks GET and POST read catalogs, preserves raw receipts and verifies returned account identity. Each request adds `analytics` metadata (account, platform, source_url, definition, scope, distribution) and inspected dotted `fields` mappings for account, resource_id, metric names, dates and source_url where supplied. Source URLs must identify the specific profile/post. Follow user-approved scope and applicable spend authorization; do not recollect automatically or replay uncertain charges. The Studio plan/approval/collect actions expose this contract to both UI and agents.

Put dashboard and profile review in Analytics & Growth, and rendered caption/visual review in Production. Use `experiment-feedback` for interpretation and next experiments, keeping personal and business accounts separate even when content is adapted between them.
