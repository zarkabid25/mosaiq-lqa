"""
Pipeline utility functions for MosAIQ-LQA AI processing pipeline.
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def normalize_mqm_response(response: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Normalize an AI response to the canonical segments-array format.

    Handles two historical formats:

    Old Agent-1 format:
        {"corrections": {"edited_target": "..."}, "errors": [...]}

    Old Agent-2 format:
        {"status": "...", "errors": [...], "corrections": {...}}

    New canonical format (both agents):
        {
            "status": "...",           # Agent-2 only
            "segments": [
                {
                    "edited_target": "...",
                    "errors": [
                        {"category": "...", "severity": "...", "rationale": "..."}
                    ]
                }
            ]
        }

    Returns the response unchanged if it is already in canonical format,
    with errors normalised (category/subcategory merged).
    """
    if not response or not isinstance(response, dict):
        return response or {}

    def _normalise_errors(raw_errors: list) -> list:
        result = []
        for err in (raw_errors or []):
            if not isinstance(err, dict):
                continue
            category = err.get("category", "") or ""
            subcategory = err.get("subcategory", "") or ""
            full_cat = f"{category}/{subcategory}" if subcategory else category
            result.append({
                "category": full_cat,
                "severity": err.get("severity", "") or "",
                "rationale": err.get("rationale", "") or "",
            })
        return result

    # Already in canonical format — just normalise errors inside
    if "segments" in response:
        for seg in response.get("segments", []):
            if isinstance(seg, dict):
                seg["errors"] = _normalise_errors(seg.get("errors", []))
        return response

    # Convert old format → canonical
    out: Dict[str, Any] = {}

    if "status" in response:
        out["status"] = response["status"]

    corrections = response.get("corrections") or {}
    errors = response.get("errors") or []

    out["segments"] = [
        {
            "edited_target": corrections.get("edited_target", "") if isinstance(corrections, dict) else "",
            "errors": _normalise_errors(errors),
        }
    ]
    return out


def dedupe_tb_matches(matches) -> List[Dict[str, Any]]:
    """
    Deduplicate term-base matches by (source_term, target_term) pair.
    Tolerates non-list input and non-dict entries gracefully.
    """
    if not isinstance(matches, list):
        return []

    seen: set = set()
    result: List[Dict[str, Any]] = []

    for match in matches:
        if not isinstance(match, dict):
            continue
        key = (
            str(match.get("source_term", "")),
            str(match.get("target_term", "")),
        )
        if key not in seen:
            seen.add(key)
            result.append(match)

    return result
