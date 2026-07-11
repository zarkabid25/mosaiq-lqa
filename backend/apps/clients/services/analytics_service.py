import logging
from datetime import timedelta
from collections import defaultdict

from django.db.models import (
    Avg,
    Count,
    F,
    Q,
    Sum,
    Case,
    When,
    Value,
    IntegerField,
    FloatField,
    CharField,
    OuterRef,
    Subquery,
)
from django.db.models.functions import TruncWeek, TruncMonth, TruncDay, TruncYear
from django.utils import timezone

from apps.jobs.models import Job
from apps.lqa.models import (
    AIProcessingResult,
    FirstReview,
    Translation,
    Reviewer2,
    Arbitrator,
)
from apps.projects.models import Project
from apps.quality.models import QualityResult

logger = logging.getLogger(__name__)

GRANULARITY_TRUNC = {
    "daily": TruncDay,
    "weekly": TruncWeek,
    "monthly": TruncMonth,
    "yearly": TruncYear,
}

# Order of review stages from earliest (AI) to latest (Arbitrator).
# The "final stage" score for a job is the QualityResult for the highest-order
# stage that has a result — this is what the dashboard should display, not an
# average across every stage.
STAGE_ORDER = {
    "ai_processing": 1,
    "reviewer_1": 2,
    "translator": 3,
    "reviewer_2": 4,
    "arbitrator": 5,
}


def final_stage_score_subquery():
    """ORM subquery returning the score_percent of a job's final-stage QualityResult."""
    stage_order_case = Case(
        *[When(stage=s, then=Value(v)) for s, v in STAGE_ORDER.items()],
        default=Value(0),
        output_field=IntegerField(),
    )
    return (
        QualityResult.objects.filter(job=OuterRef("pk"))
        .annotate(_stage_order=stage_order_case)
        .order_by("-_stage_order")
        .values("score_percent")[:1]
    )


class ClientAnalyticsService:
    """Service for computing client-level analytics data."""

    def __init__(self, client_id, date_from=None, date_to=None, granularity="weekly",
                 project_id=None, language_id=None, project_ids=None,
                 source_language_ids=None, target_language_ids=None,
                 linguist_ids=None, workflow=None):
        self.client_id = client_id
        self.date_to = date_to or timezone.now()
        self.date_from = date_from or (self.date_to - timedelta(days=30))
        self.granularity = granularity
        # Legacy single filters
        self.project_id = project_id
        self.language_id = language_id
        # New multi-select filters
        self.project_ids = project_ids or []
        self.source_language_ids = source_language_ids or []
        self.target_language_ids = target_language_ids or []
        self.linguist_ids = linguist_ids or []
        self.workflow = workflow

        # Compute previous period for delta comparisons
        period_length = (self.date_to - self.date_from)
        self.prev_date_from = self.date_from - period_length
        self.prev_date_to = self.date_from

    # ------------------------------------------------------------------
    # Base querysets
    # ------------------------------------------------------------------

    def _base_jobs_qs(self, date_from=None, date_to=None):
        """Return jobs for this client within the given date range."""
        qs = Job.objects.filter(
            project__client__client_id=self.client_id,
            is_deleted=False,
        )
        if date_from and date_to:
            qs = qs.filter(created_at__gte=date_from, created_at__lte=date_to)
        # Legacy single filters (backward compatible)
        if self.project_id:
            qs = qs.filter(project_id=self.project_id)
        if self.language_id:
            qs = qs.filter(target_language_id=self.language_id)
        # New multi-select filters
        if self.project_ids:
            qs = qs.filter(project_id__in=self.project_ids)
        if self.source_language_ids:
            qs = qs.filter(source_language_id__in=self.source_language_ids)
        if self.target_language_ids:
            qs = qs.filter(target_language_id__in=self.target_language_ids)
        if self.linguist_ids:
            qs = qs.filter(
                Q(reviewer_id__in=self.linguist_ids) |
                Q(translator_id__in=self.linguist_ids) |
                Q(arbitrator_id__in=self.linguist_ids)
            )
        if self.workflow:
            qs = qs.filter(stages=self.workflow)
        return qs

    def _current_jobs_qs(self):
        return self._base_jobs_qs(self.date_from, self.date_to)

    def _prev_jobs_qs(self):
        return self._base_jobs_qs(self.prev_date_from, self.prev_date_to)

    def _ai_results_for_jobs(self, jobs_qs):
        return AIProcessingResult.objects.filter(
            job__in=jobs_qs,
            is_deleted=False,
            processing_status="completed",
        )

    # ------------------------------------------------------------------
    # 1. Summary stats
    # ------------------------------------------------------------------

    def get_summary(self):
        """Top-level KPI cards: avg quality, pass rate, volume, top error."""
        current_jobs = self._current_jobs_qs()
        prev_jobs = self._prev_jobs_qs()

        # Avg quality score — use ONLY the final-stage score for each job, then
        # average those across jobs (one score per job, not one per stage).
        current_quality = (
            current_jobs.annotate(final_score=Subquery(final_stage_score_subquery()))
            .filter(final_score__isnull=False)
            .aggregate(avg=Avg("final_score"))["avg"]
            or 0
        )
        prev_quality = (
            prev_jobs.annotate(final_score=Subquery(final_stage_score_subquery()))
            .filter(final_score__isnull=False)
            .aggregate(avg=Avg("final_score"))["avg"]
            or 0
        )

        quality_delta = round(current_quality - prev_quality, 1)

        # Pass rate — restored: count jobs with any passing stage, per client spec
        # ("Pass Rate — No Changes Needed" in Analytics-Metrics-changes_required.txt).
        quality_results = QualityResult.objects.filter(job__in=current_jobs)
        total_scored = quality_results.values("job").distinct().count()
        total_passed = (
            quality_results.filter(is_pass=True).values("job").distinct().count()
        )

        # Total volume (words)
        total_words = current_jobs.aggregate(
            total=Sum("total_words_count")
        )["total"] or 0

        # Top error category
        ai_results = self._ai_results_for_jobs(current_jobs)
        prev_ai_results = self._ai_results_for_jobs(prev_jobs)

        current_errors = self._count_error_categories(ai_results)
        prev_errors = self._count_error_categories(prev_ai_results)

        top_error_category = None
        top_error_count = 0
        top_error_delta = 0
        if current_errors:
            top_error_category = max(current_errors, key=current_errors.get)
            top_error_count = current_errors[top_error_category]
            current_total = sum(current_errors.values()) or 1
            prev_total = sum(prev_errors.values()) or 1
            current_pct = (top_error_count / current_total) * 100
            prev_pct = (
                (prev_errors.get(top_error_category, 0) / prev_total) * 100
            )
            top_error_delta = round(current_pct - prev_pct, 1)

        return {
            "avg_quality_score": round(current_quality, 1),
            "avg_quality_score_delta": quality_delta,
            "pass_rate": round((total_passed / total_scored * 100) if total_scored else 0, 1),
            "jobs_passed": total_passed,
            "jobs_processed": total_scored,
            "total_volume_words": total_words,
            "top_error": {
                "category": top_error_category.split("/")[0].strip() if top_error_category and "/" in top_error_category else top_error_category,
                "sub_category": top_error_category.split("/", 1)[1].strip() if top_error_category and "/" in top_error_category else "",
                "count": top_error_count,
                "delta_percent": top_error_delta,
            },
        }

    # ------------------------------------------------------------------
    # 2. Error breakdown
    # ------------------------------------------------------------------

    def get_error_breakdown(self):
        """Error counts by category × severity for bar chart."""
        ai_results = self._ai_results_for_jobs(self._current_jobs_qs())

        breakdown = defaultdict(lambda: {"critical": 0, "major": 0, "minor": 0})

        for n in range(1, 4):
            cat_field = f"error_{n}_category"
            sev_field = f"error_{n}_severity"

            rows = (
                ai_results
                .exclude(**{cat_field: ""})
                .exclude(**{cat_field: None})
                .values(cat_field, sev_field)
                .annotate(count=Count("id"))
            )
            for row in rows:
                category = (row[cat_field] or "").strip().lower()
                severity = (row[sev_field] or "").strip().lower()
                if category and severity in ("critical", "major", "minor"):
                    breakdown[category][severity] += row["count"]

        # Sort by total errors descending
        result = []
        for category, severities in sorted(
            breakdown.items(), key=lambda x: sum(x[1].values()), reverse=True
        ):
            titled = category.title()
            if "/" in titled:
                cat_part, base_part = titled.split("/", 1)
                cat_part = cat_part.strip()
                base_part = base_part.strip()
            else:
                cat_part = titled
                base_part = ""
            result.append({
                "category": cat_part,
                "sub_category": base_part,
                "critical": severities["critical"],
                "major": severities["major"],
                "minor": severities["minor"],
                "total": sum(severities.values()),
            })

        return result

    # ------------------------------------------------------------------
    # 3. Quality trend
    # ------------------------------------------------------------------

    def get_quality_trend(self):
        """Quality scores over time, grouped by target language and granularity."""
        trunc_fn = GRANULARITY_TRUNC.get(self.granularity, TruncWeek)
        current_jobs = self._current_jobs_qs()

        rows = (
            QualityResult.objects.filter(job__in=current_jobs)
            .annotate(
                period=trunc_fn("created_at"),
                language_name=F("job__target_language__name"),
                language_code=F("job__target_language__code"),
            )
            .values("period", "language_name", "language_code")
            .annotate(avg_score=Avg("score_percent"))
            .order_by("period", "language_name")
        )

        # Group by language for charting
        languages = {}
        for row in rows:
            lang = row["language_name"] or "Unknown"
            if lang not in languages:
                languages[lang] = {
                    "language": lang,
                    "language_code": row["language_code"] or "",
                    "data_points": [],
                }
            languages[lang]["data_points"].append({
                "period": row["period"].isoformat() if row["period"] else None,
                "avg_score": round(row["avg_score"] or 0, 1),
            })

        return list(languages.values())

    # ------------------------------------------------------------------
    # 4. Project risk matrix
    # ------------------------------------------------------------------

    def get_risk_matrix(self):
        """Average final-stage quality score per project × target language,
        plus a language-level roll-up across all projects.

        Previously this computed an "errors per 1000 words" risk density score.
        It now reports the average final-stage quality score so users can
        compare which languages perform better or worse (per the locked client
        spec). Higher value = better quality.

        The response keeps the original `projects` grid for backward compatible
        rendering and adds `overall_by_language` — a per-language average
        across all of this client's scored jobs — so the panel can pin a
        single "All projects" row at the top that answers the explicit
        "compare which languages perform better or worse" requirement.
        """
        current_jobs = self._current_jobs_qs().annotate(
            final_score=Subquery(final_stage_score_subquery())
        ).filter(final_score__isnull=False)

        # Per-project × language averages (existing grid rows)
        per_project_rows = (
            current_jobs
            .values(
                "project__id",
                "project__project_name",
                "target_language__id",
                "target_language__name",
                "target_language__code",
            )
            .annotate(
                avg_quality=Avg("final_score"),
                job_count=Count("id"),
            )
        )

        # Language-level roll-up across all projects for this client (new)
        per_language_rows = (
            current_jobs
            .values(
                "target_language__name",
                "target_language__code",
            )
            .annotate(
                avg_quality=Avg("final_score"),
                job_count=Count("id"),
            )
        )

        projects = {}
        all_languages = {}

        for row in per_project_rows:
            project_name = row["project__project_name"] or "Unknown"
            project_id = row["project__id"]
            lang_code = row["target_language__code"] or "??"
            lang_name = row["target_language__name"] or "Unknown"
            avg_quality = row["avg_quality"]

            if avg_quality is None:
                continue

            all_languages[lang_code] = lang_name

            if project_name not in projects:
                projects[project_name] = {
                    "project_id": project_id,
                    "project_name": project_name,
                    "languages": {},
                }
            projects[project_name]["languages"][lang_code] = round(avg_quality, 1)

        overall_by_language = {}
        for row in per_language_rows:
            lang_code = row["target_language__code"] or "??"
            lang_name = row["target_language__name"] or "Unknown"
            avg_quality = row["avg_quality"]
            if avg_quality is None:
                continue
            all_languages.setdefault(lang_code, lang_name)
            overall_by_language[lang_code] = {
                "avg_quality_score": round(avg_quality, 1),
                "job_count": row["job_count"],
            }

        return {
            "languages": [
                {"code": code, "name": name}
                for code, name in sorted(all_languages.items())
            ],
            "overall_by_language": overall_by_language,
            "projects": list(projects.values()),
        }

    # ------------------------------------------------------------------
    # 5. Analytics insights / summary
    # ------------------------------------------------------------------

    def get_insights(self):
        """Generate bullet-point analytics insights from the data."""
        summary = self.get_summary()
        error_breakdown = self.get_error_breakdown()
        quality_trend = self.get_quality_trend()

        insights = []

        # Quality delta insight
        delta = summary["avg_quality_score_delta"]
        if abs(delta) >= 0.5:
            direction = "improved" if delta > 0 else "declined"
            insights.append(
                f"Average quality score {direction} by {abs(delta)}% compared to the previous period."
            )

        # Top error insight
        top_error = summary.get("top_error", {})
        if top_error.get("category"):
            insights.append(
                f"{top_error['category']} is the leading error category, "
                f"contributing the highest weighted impact on overall quality performance "
                f"and risk exposure."
            )

        # Pass rate insight
        pass_rate = summary.get("pass_rate", 0)
        if pass_rate < 50:
            insights.append(
                f"Pass rate is at {pass_rate}% ({summary['jobs_passed']}/{summary['jobs_processed']} jobs), "
                f"indicating room for improvement in quality outcomes."
            )

        # Language-specific insights from quality trend
        for lang_data in quality_trend:
            if len(lang_data["data_points"]) >= 2:
                recent = lang_data["data_points"][-1]["avg_score"]
                previous = lang_data["data_points"][-2]["avg_score"]
                lang = lang_data["language"]
                diff = round(recent - previous, 1)

                if abs(diff) >= 2:
                    direction = "improved" if diff > 0 else "declined"
                    insights.append(
                        f"{lang} quality {direction} by {abs(diff)}% in the most recent period."
                    )
                elif recent >= 90:
                    insights.append(
                        f"{lang} continues to perform strongly, maintaining a stable average above 90%."
                    )

        return insights

    # ------------------------------------------------------------------
    # 6. Jobs efficiency
    # ------------------------------------------------------------------

    def get_jobs_efficiency(self):
        """Per-job efficiency metrics: score, AI precision, pushback, hold, arbitration.

        Includes every completed job in the period (no score-based filter) and
        reports the final-stage quality score per job so this column is
        consistent with the summary card and the quality matrix.
        """
        current_jobs = self._current_jobs_qs().filter(
            status="completed"
        ).select_related(
            "target_language", "source_language"
        )
        prev_jobs = self._prev_jobs_qs().filter(status="completed")

        results = [self._compute_job_efficiency(job) for job in current_jobs]

        # Compute previous period averages for delta calculation
        prev_avgs = self._compute_period_averages(prev_jobs)

        # Add deltas to each job
        for item in results:
            for metric in ("ai_precision", "translator_pushback", "reviewer_hold", "arbitration"):
                prev_val = prev_avgs.get(metric, 0)
                item[f"{metric}_delta"] = round(item[metric] - prev_val, 1)

        return results

    def _compute_job_efficiency(self, job):
        """Compute efficiency metrics for a single job."""
        # Quality score — use the final-stage QualityResult, not the first one
        # returned by the DB (which was effectively random and usually AI stage).
        stage_order_case = Case(
            *[When(stage=s, then=Value(v)) for s, v in STAGE_ORDER.items()],
            default=Value(0),
            output_field=IntegerField(),
        )
        quality = (
            QualityResult.objects.filter(job=job)
            .annotate(_stage_order=stage_order_case)
            .order_by("-_stage_order")
            .first()
        )
        score = round(quality.score_percent, 1) if quality and quality.score_percent else 0

        # AI Precision: % of AI results accepted by Reviewer 1
        total_reviewed = FirstReview.objects.filter(
            job=job, segment_status="completed"
        ).count()
        accepted_by_reviewer = FirstReview.objects.filter(
            job=job, segment_status="completed", action="accept"
        ).count()
        ai_precision = round(
            (accepted_by_reviewer / total_reviewed * 100) if total_reviewed else 0, 1
        )

        # Translator pushback: % of segments where translator rejected
        total_translated = Translation.objects.filter(
            job=job, segment_status="completed"
        ).count()
        translator_rejected = Translation.objects.filter(
            job=job, segment_status="completed", action="reject"
        ).count()
        translator_pushback = round(
            (translator_rejected / total_translated * 100) if total_translated else 0, 1
        )

        # Reviewer hold: % of segments held/edited by Reviewer 2
        total_r2 = Reviewer2.objects.filter(
            job=job, segment_status="completed"
        ).count()
        r2_held = Reviewer2.objects.filter(
            job=job, segment_status="completed"
        ).exclude(action="accept").count()
        reviewer_hold = round(
            (r2_held / total_r2 * 100) if total_r2 else 0, 1
        )

        # Arbitration: % of segments that reached arbitration
        total_ai_segments = AIProcessingResult.objects.filter(
            job=job, is_deleted=False, processing_status="completed"
        ).count()
        total_arbitrated = Arbitrator.objects.filter(
            job=job, segment_status="completed"
        ).count()
        arbitration = round(
            (total_arbitrated / total_ai_segments * 100) if total_ai_segments else 0, 1
        )

        return {
            "job_id": job.id,
            "job_name": job.name,
            "score": score,
            "ai_precision": ai_precision,
            "translator_pushback": translator_pushback,
            "reviewer_hold": reviewer_hold,
            "arbitration": arbitration,
        }

    def _compute_period_averages(self, jobs_qs):
        """Compute average efficiency metrics across a set of jobs."""
        jobs = list(jobs_qs.select_related("target_language", "source_language")[:50])
        if not jobs:
            return {}

        totals = defaultdict(float)
        count = len(jobs)

        for job in jobs:
            data = self._compute_job_efficiency(job)
            for metric in ("ai_precision", "translator_pushback", "reviewer_hold", "arbitration"):
                totals[metric] += data[metric]

        return {k: round(v / count, 1) for k, v in totals.items()}

    # ------------------------------------------------------------------
    # Helper methods
    # ------------------------------------------------------------------

    def _count_error_categories(self, ai_results_qs):
        """Count errors by category across all 3 error slots."""
        counts = defaultdict(int)
        for n in range(1, 4):
            cat_field = f"error_{n}_category"
            rows = (
                ai_results_qs
                .exclude(**{cat_field: ""})
                .exclude(**{cat_field: None})
                .values(cat_field)
                .annotate(count=Count("id"))
            )
            for row in rows:
                category = (row[cat_field] or "").strip().lower()
                if category:
                    counts[category] += row["count"]
        return dict(counts)

    def _total_errors_annotation(self):
        """Annotation to count total errors per job group."""
        return Sum(
            Case(
                When(
                    Q(
                        pk__in=AIProcessingResult.objects.filter(
                            is_deleted=False, processing_status="completed"
                        )
                        .exclude(error_1_category="")
                        .exclude(error_1_category=None)
                        .values("pk")
                    ),
                    then=Value(1),
                ),
                default=Value(0),
                output_field=IntegerField(),
            )
        )
