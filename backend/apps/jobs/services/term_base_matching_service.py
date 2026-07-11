import logging
from typing import Dict, List, Any, Optional
from django.db import transaction
from django.utils import timezone

from apps.jobs.models import Job
from apps.term_base.models import TermBaseEntry, TermBaseMatch

logger = logging.getLogger(__name__)


class TermBaseNotReadyError(Exception):
    """
    Raised when a job's attached term base cannot be used for matching —
    missing, unprocessed, empty, or malformed. Has a `reason` code suitable
    for machine handling (API responses, JobLog categorisation) and a
    `message` for human-readable surfaces.
    """

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason
        self.message = message


class TermBaseMatchingService:
    """
    Service for matching job segments against term base entries
    """

    @classmethod
    def match_job_segments(
        cls, job_id: int, segments_data: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Match job segments against term base entries

        Args:
            job_id: ID of the job
            segments_data: List of segments with source text

        Returns:
            Dict with matching results
        """
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)

            existing_matches_count = TermBaseMatch.objects.filter(
                job=job, is_deleted=False
            ).count()
            if existing_matches_count > 0:
                logger.info(
                    "TB match skipped for job %s: %d existing matches already present",
                    job_id,
                    existing_matches_count,
                )
                return {
                    "success": True,
                    "message": f"Term base matches already exist ({existing_matches_count} matches). Skipping matching process.",
                    "matches_count": existing_matches_count,
                    "stored_count": existing_matches_count,
                    "skipped": True,
                }

            try:
                term_base_entries = cls._get_term_base_entries(job)
            except TermBaseNotReadyError as exc:
                logger.error(
                    "TB match failed for job %s: reason=%s message=%s",
                    job_id,
                    exc.reason,
                    exc.message,
                )
                return {
                    "success": False,
                    "error": exc.message,
                    "reason": exc.reason,
                    "matches_count": 0,
                    "stored_count": 0,
                }

            logger.info(
                "TB match starting for job %s: %d segments vs %d TB entries",
                job_id,
                len(segments_data),
                len(term_base_entries),
            )

            matches = cls._match_segments_against_term_base(
                job, segments_data, term_base_entries
            )
            stored_matches = cls._store_matches(job, matches)

            logger.info(
                "TB match finished for job %s: found=%d stored=%d",
                job_id,
                len(matches),
                stored_matches,
            )
            return {
                "success": True,
                "message": f"Found {len(matches)} matches, stored {stored_matches}",
                "matches_count": len(matches),
                "stored_count": stored_matches,
            }

        except Job.DoesNotExist:
            return {"success": False, "error": "Job not found", "reason": "job_not_found"}
        except Exception as e:
            logger.exception("TB match unexpected failure for job %s", job_id)
            return {
                "success": False,
                "error": f"Failed to match segments: {str(e)}",
                "reason": "unexpected_error",
            }

    @classmethod
    def _get_term_base_entries(cls, job: Job) -> List[Dict[str, str]]:
        """
        Get term base data directly from dataframe_backup.

        Raises TermBaseNotReadyError with a specific reason if the attached
        TB is missing, unprocessed, empty, or has an unrecognised entry
        format. Callers should catch this and surface a user-visible error
        (JobLog, logs, API response) rather than returning zero matches
        silently.
        """
        if not job.term_base_id:
            raise TermBaseNotReadyError(
                "no_term_base",
                f"Job {job.id} has no term base attached — matching cannot run.",
            )

        term_base_config = job.term_base

        if not term_base_config.dataframe_backup:
            raise TermBaseNotReadyError(
                "empty_dataframe_backup",
                f"Term base {term_base_config.id} ({term_base_config.name!r}) "
                f"has no dataframe_backup. The glossary upload probably never "
                f"completed the column-selection step (is_processed="
                f"{term_base_config.is_processed}). Re-upload the glossary "
                f"and ensure source/target columns are confirmed.",
            )

        dataframe_backup = term_base_config.dataframe_backup
        logger.info(
            "TB %s (%r) dataframe_backup: %d raw entries",
            term_base_config.id,
            term_base_config.name,
            len(dataframe_backup),
        )

        # Working TBs store entries as [{source_term: target_term}, ...] —
        # single-key dicts whose key IS the source term. A secondary code
        # path (term_base_manager.py) can produce {col_header: value, ...}
        # shapes; handle both so legacy TBs don't silently mismatch.
        term_base_data: List[Dict[str, str]] = []
        src_header = (term_base_config.src_header or "").strip()
        trg_header = (term_base_config.trg_header or "").strip()

        for entry in dataframe_backup:
            if not isinstance(entry, dict) or not entry:
                continue

            # Multi-key format via src_header/trg_header (defensive branch)
            if (
                src_header
                and trg_header
                and src_header in entry
                and trg_header in entry
            ):
                source_term = entry[src_header]
                target_term = entry[trg_header]
            # Single-key format: [{source_term: target_term}, ...]
            elif len(entry) == 1:
                source_term = next(iter(entry.keys()))
                target_term = next(iter(entry.values()))
            else:
                continue  # unknown shape, skip

            if source_term and target_term:
                s = str(source_term).strip()
                t = str(target_term).strip()
                if s and t and s.lower() != "nan" and t.lower() != "nan":
                    term_base_data.append(
                        {"source_term": s, "target_term": t}
                    )

        if not term_base_data:
            raise TermBaseNotReadyError(
                "no_valid_entries",
                f"Term base {term_base_config.id} ({term_base_config.name!r}) "
                f"has {len(dataframe_backup)} raw row(s) but produced 0 "
                f"valid source/target pairs. Likely cause: column headers "
                f"src_header={src_header!r} / trg_header={trg_header!r} do "
                f"not match the stored entry shape, or entries are empty/"
                f"'nan'.",
            )

        logger.info(
            "TB %s extracted %d valid entries (%.0f%% of raw rows)",
            term_base_config.id,
            len(term_base_data),
            100 * len(term_base_data) / max(len(dataframe_backup), 1),
        )
        return term_base_data

    @classmethod
    def _match_segments_against_term_base(
        cls,
        job: Job,
        segments_data: List[Dict[str, Any]],
        term_base_entries: List[Dict[str, str]],
    ) -> List[Dict[str, Any]]:
        """
        Match segments against term base entries.

        Performance: lookup arrays + a (src_lower, trg) → entry index are
        built ONCE here and passed to ``_find_matches_for_text`` so the
        inner loop is O(N+M) per segment instead of O(N×M). On a 15k×5k
        workload this is ~10–30× faster than the previous per-segment
        rebuild + nested-list-scan approach.
        """
        matches: List[Dict[str, Any]] = []

        if not term_base_entries:
            return matches

        # ── Build matcher state ONCE for the whole batch ──────────────────────
        src_terms_lower = [entry["source_term"].lower() for entry in term_base_entries]
        src_terms_orig = [entry["source_term"] for entry in term_base_entries]
        trg_terms = [entry["target_term"] for entry in term_base_entries]

        # Set of single-word TB sources, used for O(1) intersection in Stage 1.
        # Multi-word terms ("InfinityLab Sample ID Reader") aren't candidates
        # for whole-word lookup so they're routed straight to fuzzy stage.
        single_word_tb_set = {
            s_low for s_low, s_orig in zip(src_terms_lower, src_terms_orig)
            if " " not in s_orig
        }

        # (src_lower, trg) → entry lookup so result-building is O(1) instead
        # of an O(N) `for entry in term_base_entries` scan per match.
        entry_index: Dict[tuple, Dict[str, str]] = {
            (s_low, t): entry
            for s_low, t, entry in zip(
                src_terms_lower, trg_terms, term_base_entries
            )
        }

        for segment in segments_data:
            segment_order = segment.get("segment_order")
            source_text = segment.get(job.source_column, "")  # Use job.source_column

            if not source_text or not segment_order:
                continue

            segment_matches = cls._find_matches_for_text(
                source_text,
                term_base_entries,
                src_terms_lower=src_terms_lower,
                src_terms_orig=src_terms_orig,
                trg_terms=trg_terms,
                single_word_tb_set=single_word_tb_set,
                entry_index=entry_index,
                threshold=85,  # Same as MosAIQ-LQA default
                min_len_fuzzy=5,  # Same as MosAIQ-LQA default
            )

            for match in segment_matches:
                match["job_id"] = job.id
                match["segment_order"] = segment_order
                # Use the individual matched term, not the entire source text
                match["matched_source"] = match["source_term"]
                match["matched_target"] = match["target_term"]

            matches.extend(segment_matches)

        return matches

    @classmethod
    def _find_matches_for_text(
        cls,
        text: str,
        term_base_entries: List[Dict[str, str]],
        *,
        src_terms_lower: Optional[List[str]] = None,
        src_terms_orig: Optional[List[str]] = None,
        trg_terms: Optional[List[str]] = None,
        single_word_tb_set: Optional[set] = None,
        entry_index: Optional[Dict[tuple, Dict[str, str]]] = None,
        threshold: int = 85,
        min_len_fuzzy: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Find matches for a given text against term base entries.

        Two-stage approach (same as MosAIQ-LQA):
          1. Exact whole-word matches via set.intersection (O(N+M) total)
          2. Fuzzy partial-ratio matches via RapidFuzz

        ``src_terms_lower``/``src_terms_orig``/``trg_terms``/``single_word_tb_set``/
        ``entry_index`` are optional pre-built batch indices. When omitted
        they're computed from ``term_base_entries`` for backwards compatibility
        (single-segment callers); pass them in for hot-path batch matching to
        avoid O(N²) rebuilds.
        """
        if not text:
            return []

        # Build batch indices on-demand for legacy single-call callers.
        if src_terms_lower is None:
            src_terms_lower = [e["source_term"].lower() for e in term_base_entries]
        if src_terms_orig is None:
            src_terms_orig = [e["source_term"] for e in term_base_entries]
        if trg_terms is None:
            trg_terms = [e["target_term"] for e in term_base_entries]
        if single_word_tb_set is None:
            single_word_tb_set = {
                s_low for s_low, s_orig in zip(src_terms_lower, src_terms_orig)
                if " " not in s_orig
            }
        if entry_index is None:
            entry_index = {
                (s_low, t): entry
                for s_low, t, entry in zip(
                    src_terms_lower, trg_terms, term_base_entries
                )
            }

        matches = cls._get_tb_matches(
            text,
            src_terms_lower,
            src_terms_orig,
            trg_terms,
            single_word_tb_set=single_word_tb_set,
            threshold=threshold,
            min_len_fuzzy=min_len_fuzzy,
        )

        # O(1) per match via the (src_lower, trg) → entry index instead of
        # an inner `for entry in term_base_entries` scan.
        result: List[Dict[str, Any]] = []
        for match in matches:
            entry = entry_index.get((match["src"].lower(), match["trg"]))
            if entry is None:
                # Defensive: should never happen because matches came from
                # the same term_base_entries list.
                continue
            result.append(
                {
                    "source_term": entry["source_term"],
                    "target_term": entry["target_term"],
                    "match_score": match["score"] / 100.0,
                    "matched_source": match["src"],
                    "matched_target": match["trg"],
                    "match_type": cls._determine_match_type(
                        match["score"] / 100.0, text, entry["source_term"]
                    ),
                }
            )

        return result

    @classmethod
    def _get_tb_matches(
        cls,
        source_segment: str,
        src_terms_lower: List[str],
        src_terms_orig: List[str],
        trg_terms: List[str],
        *,
        single_word_tb_set: Optional[set] = None,
        threshold: int = 95,
        min_len_fuzzy: int = 4,
    ) -> List[Dict[str, str | int]]:
        """
        Two-stage exact+fuzzy matcher (same as MosAIQ-LQA).

        Returns the original-casing TB term and drops shorter terms
        fully covered by longer exact matches.

        Performance: when ``single_word_tb_set`` is provided, Stage 1 uses
        ``set.intersection`` to find exact whole-word matches in O(N+M)
        instead of iterating every TB term. This is the dominant speedup
        for large term bases (5k+ entries).
        """
        import re

        if not source_segment:
            return []

        src_low_seg = source_segment.lower()
        words_in_seg = set(re.findall(r"\w+", src_low_seg))

        exact_hits: List[Dict[str, str | int]] = []
        exact_src_terms: List[str] = []  # ordered list (longest-first wins)
        exact_src_set: set = set()       # case-folded set for O(1) overlap test
        fuzzy_src: List[str] = []
        fuzzy_orig: List[str] = []
        fuzzy_trg: List[str] = []

        # ── Stage 1 : exact whole-word search ───────────────────────────────────
        if single_word_tb_set is not None:
            # Fast path: O(N+M) set intersection.
            #
            # Build a lowercase → (orig, trg) lookup once. We can't do this
            # earlier (in the batch builder) without changing the signature,
            # but doing it here is still O(N) per call vs the previous
            # O(N×M) loop, and the dict cost is amortised by the savings
            # on segments with many candidate matches.
            tb_word_lookup: Dict[str, tuple] = {}
            multi_word_indices: List[int] = []
            for i, (s_low, s_orig, t_term) in enumerate(
                zip(src_terms_lower, src_terms_orig, trg_terms)
            ):
                if " " in s_orig:
                    multi_word_indices.append(i)
                else:
                    # Last write wins for duplicate single-word source terms,
                    # which matches the previous behaviour (later entry
                    # overrode earlier one in the linear scan).
                    tb_word_lookup[s_low] = (s_orig, t_term)

            # Hits = words that appear in BOTH the segment AND the TB.
            hit_words = single_word_tb_set & words_in_seg
            # Sort by length DESC so longer terms are accepted first and
            # shorter overlapping ones are filtered out by the overlap test.
            for s_low in sorted(hit_words, key=len, reverse=True):
                lookup = tb_word_lookup.get(s_low)
                if lookup is None:
                    continue
                s_orig, t_term = lookup
                if not cls._contains_longer_match(
                    s_orig, exact_src_terms, accepted_set=exact_src_set
                ):
                    exact_hits.append({"src": s_orig, "trg": t_term, "score": 100})
                    exact_src_terms.append(s_orig)
                    exact_src_set.add(s_orig.lower())

            # Multi-word terms always go to fuzzy stage.
            for i in multi_word_indices:
                fuzzy_src.append(src_terms_lower[i])
                fuzzy_orig.append(src_terms_orig[i])
                fuzzy_trg.append(trg_terms[i])

            # Single-word terms that did NOT exact-match get a chance at fuzzy
            # if they're long enough.
            for s_low, s_orig, t_term in zip(
                src_terms_lower, src_terms_orig, trg_terms
            ):
                if " " in s_orig:
                    continue
                if s_low in hit_words:
                    continue
                if len(s_orig) >= min_len_fuzzy:
                    fuzzy_src.append(s_low)
                    fuzzy_orig.append(s_orig)
                    fuzzy_trg.append(t_term)
        else:
            # Legacy path (no batch index passed): keep original behaviour
            # for backwards compatibility with single-segment callers.
            for s_low, s_orig, t_term in zip(
                src_terms_lower, src_terms_orig, trg_terms
            ):
                if " " in s_orig:
                    fuzzy_src.append(s_low)
                    fuzzy_orig.append(s_orig)
                    fuzzy_trg.append(t_term)
                    continue

                if s_low in words_in_seg:
                    if not cls._contains_longer_match(
                        s_orig, exact_src_terms, accepted_set=exact_src_set
                    ):
                        exact_hits.append(
                            {"src": s_orig, "trg": t_term, "score": 100}
                        )
                        exact_src_terms.append(s_orig)
                        exact_src_set.add(s_orig.lower())
                elif len(s_orig) >= min_len_fuzzy:
                    fuzzy_src.append(s_low)
                    fuzzy_orig.append(s_orig)
                    fuzzy_trg.append(t_term)

        # ── Stage 2 : fuzzy partial-ratio ───────────────────────────────────────
        fuzzy_hits: List[Dict[str, str | int]] = []
        if fuzzy_src:
            try:
                from rapidfuzz import process, fuzz

                matches = process.extract(
                    src_low_seg,
                    fuzzy_src,
                    scorer=fuzz.partial_ratio,
                    score_cutoff=threshold,
                )
                for _match_low, score, idx in matches:
                    s_orig = fuzzy_orig[idx]
                    # drop if the fuzzy hit is inside a longer exact hit
                    if cls._contains_longer_match(s_orig, exact_src_terms):
                        continue
                    fuzzy_hits.append(
                        {"src": s_orig, "trg": fuzzy_trg[idx], "score": score}
                    )
            except ImportError:
                # Fallback if rapidfuzz is not available
                logger.warning("RapidFuzz not available, using fallback matching")
                for s_low, s_orig, t_term in zip(fuzzy_src, fuzzy_orig, fuzzy_trg):
                    if s_low in src_low_seg and not cls._contains_longer_match(
                        s_orig, exact_src_terms
                    ):
                        fuzzy_hits.append({"src": s_orig, "trg": t_term, "score": 85})

        return exact_hits + fuzzy_hits

    @classmethod
    def _contains_longer_match(
        cls,
        candidate: str,
        accepted: List[str],
        *,
        accepted_set: Optional[set] = None,
    ) -> bool:
        """
        Return True if *candidate* is a substring (case-insensitive) of any term
        already accepted. Used to remove 'sampler' after we kept
        'Agilent InfinityLab Sample ID Reader'.

        Performance: when ``accepted_set`` (a set of pre-lowercased accepted
        terms) is provided, the exact-equality short-circuit is O(1). The
        substring-containment check still iterates the list (which is
        unavoidable for "is candidate INSIDE any accepted?"), but on the
        common path of small ``accepted`` lists (<10 entries) this is fine.
        """
        cand_low = candidate.lower()
        # Fast path: exact membership via set lookup.
        if accepted_set is not None and cand_low in accepted_set:
            return True
        # Fallback path: substring containment scan.
        if not accepted:
            return False
        return any(cand_low in acc.lower() for acc in accepted)

    @classmethod
    def _determine_match_type(cls, score: float, text: str, term: str) -> str:
        """Determine the type of match based on score"""
        if score == 1.0:
            return "exact"
        elif score >= 0.95:
            return "fuzzy"
        elif score >= 0.85:
            return "partial"
        else:
            return "context"

    @classmethod
    def _store_matches(cls, job: Job, matches: List[Dict[str, Any]]) -> int:
        """Store matches in the database.

        Race-safe: uses ``bulk_create(ignore_conflicts=True)`` so concurrent
        runs against the same (job, segment_order, matched_source,
        matched_target) tuple become no-ops on the duplicate rows instead of
        raising ``IntegrityError``. The early-exit guard in
        ``match_job_segments`` short-circuits when matches already exist;
        this guards the narrow window where two tasks both pass that check
        before either commits.
        """
        if not matches:
            return 0

        objs = [
            TermBaseMatch(
                job=job,
                segment_order=m["segment_order"],
                match_score=m["match_score"],
                matched_source=m["matched_source"],
                matched_target=m["matched_target"],
                match_type=m["match_type"],
            )
            for m in matches
        ]

        try:
            TermBaseMatch.objects.bulk_create(objs, ignore_conflicts=True)
        except Exception as e:
            logger.error(f"Error storing matches: {str(e)}")
            raise

        # bulk_create with ignore_conflicts doesn't reliably populate PKs;
        # query for the actual stored count instead.
        stored_count = TermBaseMatch.objects.filter(
            job=job, is_deleted=False
        ).count()
        logger.info(f"Stored {stored_count} term base matches for job {job.id}")
        return stored_count

    @classmethod
    def get_job_matches(
        cls, job_id: int, segment_order: Optional[int] = None
    ) -> List[TermBaseMatch]:
        """Get term base matches for a job or specific segment"""
        try:
            query = TermBaseMatch.objects.filter(job_id=job_id, is_deleted=False)

            if segment_order:
                query = query.filter(segment_order=segment_order)

            return query.order_by("segment_order", "-match_score")

        except Exception as e:
            logger.error(f"Error getting job matches: {str(e)}")
            return []

    @classmethod
    def cleanup_old_matches(cls, days_old: int = 30) -> int:
        """Clean up old term base matches"""
        return TermBaseMatch.cleanup_old_matches(days_old)
