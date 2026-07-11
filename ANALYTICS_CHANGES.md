# Analytics dashboard — final-stage score fix

Backend changes live in
[`backend/apps/clients/services/analytics_service.py`](backend/apps/clients/services/analytics_service.py).
Frontend changes live in
[`frontend/components/clients/client-analytics-tab.tsx`](frontend/components/clients/client-analytics-tab.tsx)
and [`frontend/services/clientAnalyticsService.ts`](frontend/services/clientAnalyticsService.ts).

## Unifying principle

The dashboard consistently uses **the final-stage quality score of each job**
— never an average across stages and never the AI-stage score as a stand-in
for the whole job.

"Final stage" = the `QualityResult` row for the highest-ordered stage that
has a result for that job, using this order:

```
ai_processing → reviewer_1 → translator → reviewer_2 → arbitrator
```

A module-level helper `final_stage_score_subquery()` encapsulates this lookup
so every metric reaches for the same number.

## What changed

### 1. Average Quality Score (`get_summary`)
- **Before:** averaged `QualityResult.score_percent` across every stage of every
  job — a job with 5 stages contributed 5 numbers.
- **After:** each job contributes exactly one number (its final-stage score),
  and those are averaged across jobs.

### 2. Risk Matrix → Language Quality Matrix (`get_risk_matrix`)
Existing panel design is preserved (project × language grid) — cell semantics
and color scale flipped, and a new **"All projects" roll-up row is pinned at
the top of the grid** to explicitly answer the locked-spec request
*"compare which languages perform better or worse."*

- **Before:** cells were `(total errors ÷ total words) × 1000` per
  project × language. Higher = worse (risk density).
- **After:** cells are the **average final-stage quality score** per
  project × language. Higher = better. First row is now **"All projects"** —
  the client-wide avg quality per language, so language comparison is a
  one-glance answer without losing the existing per-project breakdown.
- Cells formatted as `85.3%`; missing buckets render as `—`.
- Color scale uses the same 4-shade green palette as before, rescaled for
  quality brackets: `≥90` dark green, `80–89` green, `70–79` medium green,
  `<70` light green.
- Response shape is additive — adds a new `overall_by_language` field while
  keeping the existing `languages` and `projects` arrays untouched, so the
  existing grid renderer still works end-to-end.

New response shape:
```json
{
  "languages": [{ "code": "fr", "name": "French" }],
  "overall_by_language": {
    "fr": { "avg_quality_score": 85.3, "job_count": 12 }
  },
  "projects": [
    { "project_id": 1, "project_name": "Website", "languages": { "fr": 92.0 } }
  ]
}
```

### 3. Jobs Efficiency (`get_jobs_efficiency` + `_compute_job_efficiency`)
- **Before:** skipped every job whose score wasn't exactly `100.0`, and the
  per-row score came from `QualityResult.objects.filter(job=job).first()` —
  unordered, so it usually returned the AI-stage result.
- **After:** every completed job in the period is returned, and the per-row
  score is the final-stage score. The four sub-metrics (AI Precision,
  Translator Pushback, Reviewer Hold, Arbitration) are unchanged.

## Not changed

Pass Rate card, Total Volume, Top Error card, Error Breakdown chart, and
Analytics Insights are untouched. Pass Rate continues to use the existing
"any-stage is_pass" logic (the locked spec explicitly stamped Pass Rate as
"No Changes Needed").

## Deployment note

No URL renames and no breaking response fields — the new `overall_by_language`
is additive. Backend and frontend can be deployed together or in either order
without breakage, though deploying them together gives the cleanest user
experience (pinned "All projects" row appears as soon as the FE ships).
