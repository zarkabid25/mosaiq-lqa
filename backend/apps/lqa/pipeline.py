"""
MosAIQ-LQA Async Pipeline
=========================
Concurrent LQA processing using asyncio.gather + asyncio.Semaphore.

Architecture:
- Pure async — no subprocess / ProcessPoolExecutor needed for I/O-bound LLM calls.
- Django-compatible: no ORM calls inside pipeline functions.
- All DB interactions happen in the calling service (ai_processing_service.py).

DataFrame column contract
-------------------------
Input columns (must exist before calling pipeline functions):
    Segment ID  – unique identifier (int or str)
    Source      – source text
    Target      – original target text
    TB Matches  – list of term-base match dicts (may be empty list)

Columns added/updated by init_df_columns():
    Agent1_Status        – "" | "Success" | "Error"
    Agent1_Output        – raw JSON string of normalized Agent-1 response
    Agent1_Edited_Target – edited target proposed by Agent 1
    Agent1_Errors        – list[dict] with keys: category, severity, rationale
    Agent2_Status        – "" | "Accepted" | "Edited" | "Rejected" | "Error"
    Agent2_Output        – raw JSON string of normalized Agent-2 response
    Final_Target         – final target text to persist
    Final_Errors         – list[dict] with keys: category, severity, rationale
"""

import asyncio
import json
import logging
import time
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from apps.lqa.utils.pipeline_utils import normalize_mqm_response

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sentinel exceptions
# ---------------------------------------------------------------------------

class StopRequested(Exception):
    """
    Raised when a user-initiated stop signal is detected during processing.
    The checkpoint has already been saved to Redis; the caller should set
    job.ai_processing_status = "paused" and return without error.
    """
    pass


class ModelAuthFailure(Exception):
    """
    Raised when the LLM API returns a non-retryable auth/quota/not-found error.
    Contains enough context for the caller to store in job.ai_failure_reason
    and notify the frontend so the user can switch models.
    """
    def __init__(self, agent: int, model_name: str, error_msg: str):
        self.agent = agent
        self.model_name = model_name
        self.error_msg = error_msg
        super().__init__(f"Agent-{agent} model '{model_name}' failed: {error_msg}")


# Error substrings that indicate a non-retryable model auth/quota failure
_MODEL_AUTH_TOKENS = [
    "401", "403",
    "authentication", "invalid_api_key", "invalid api key",
    "permission denied", "permissiondenied",
    "quota_exceeded", "quota exceeded", "resource_exhausted",
    "model not found", "notfound", "404",
    "invalid model",
]


def _classify_llm_error(exc: Exception) -> str:
    """
    Classify an LLM exception.
    Returns "model_auth_failure" for non-retryable failures, "transient" otherwise.
    """
    s = str(exc).lower()
    if any(token in s for token in _MODEL_AUTH_TOKENS):
        return "model_auth_failure"
    return "transient"


# ---------------------------------------------------------------------------
# DataFrame initialisation
# ---------------------------------------------------------------------------

def init_df_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add output columns to *df* in-place.
    Columns that already exist are left untouched (supports resume).
    """
    if "Agent1_Status" not in df.columns:
        df["Agent1_Status"] = ""
    if "Agent1_Output" not in df.columns:
        df["Agent1_Output"] = None
    if "Agent1_Edited_Target" not in df.columns:
        df["Agent1_Edited_Target"] = df["Target"].copy()
    if "Agent1_Errors" not in df.columns:
        df["Agent1_Errors"] = [[] for _ in range(len(df))]
    if "Agent2_Status" not in df.columns:
        df["Agent2_Status"] = ""
    if "Agent2_Output" not in df.columns:
        df["Agent2_Output"] = None
    if "Final_Target" not in df.columns:
        df["Final_Target"] = df["Target"].copy()
    if "Final_Errors" not in df.columns:
        df["Final_Errors"] = [[] for _ in range(len(df))]
    return df


# ---------------------------------------------------------------------------
# Result application helpers
# ---------------------------------------------------------------------------

def apply_agent1_result(df: pd.DataFrame, idx: int, resp: Optional[Dict]) -> None:
    """
    Write a single Agent-1 LLM response into the DataFrame row at *idx*.

    On error the row keeps its original Target as Agent1_Edited_Target
    and Agent1_Errors stays empty.
    """
    if not resp or "error" in resp:
        error_msg = resp.get("error", "APIError") if isinstance(resp, dict) else "APIError"
        df.at[idx, "Agent1_Status"] = "Error"
        df.at[idx, "Agent1_Output"] = json.dumps({"error": error_msg})
        logger.warning(
            "Agent1 error for segment %s: %s",
            df.at[idx, "Segment ID"],
            error_msg,
        )
        return

    normalized = normalize_mqm_response(resp)
    df.at[idx, "Agent1_Output"] = json.dumps(normalized, ensure_ascii=False)
    df.at[idx, "Agent1_Status"] = "Success"

    segments = normalized.get("segments") or []
    if segments:
        seg = segments[0]
        edited = seg.get("edited_target") or ""
        df.at[idx, "Agent1_Edited_Target"] = edited if edited else df.at[idx, "Target"]
        df.at[idx, "Agent1_Errors"] = seg.get("errors") or []
    else:
        df.at[idx, "Agent1_Errors"] = []


def apply_agent2_result(df: pd.DataFrame, idx: int, resp: Optional[Dict]) -> None:
    """
    Write a single Agent-2 LLM response into the DataFrame row at *idx*.

    Status semantics:
        Accepted – keep Agent-1 errors/edited target as Final
        Edited   – Agent-2 rewrote errors/target; use Agent-2 values as Final
        Rejected – false positive; Final_Target = original Target, Final_Errors = []
        Error    – API / parse failure; same as Rejected
    """
    if not resp or "error" in resp:
        error_msg = resp.get("error", "APIError") if isinstance(resp, dict) else "APIError"
        df.at[idx, "Agent2_Status"] = "Error"
        df.at[idx, "Agent2_Output"] = json.dumps({"error": error_msg})
        df.at[idx, "Final_Target"] = df.at[idx, "Target"]
        df.at[idx, "Final_Errors"] = []
        logger.warning(
            "Agent2 error for segment %s: %s",
            df.at[idx, "Segment ID"],
            error_msg,
        )
        return

    normalized = normalize_mqm_response(resp)
    df.at[idx, "Agent2_Output"] = json.dumps(normalized, ensure_ascii=False)

    status = (normalized.get("status") or "").strip()
    df.at[idx, "Agent2_Status"] = status

    if status == "Accepted":
        df.at[idx, "Final_Target"] = df.at[idx, "Agent1_Edited_Target"]
        df.at[idx, "Final_Errors"] = df.at[idx, "Agent1_Errors"]

    elif status == "Edited":
        segments = normalized.get("segments") or []
        if segments:
            seg = segments[0]
            edited = seg.get("edited_target") or ""
            df.at[idx, "Final_Target"] = edited if edited else df.at[idx, "Agent1_Edited_Target"]
            df.at[idx, "Final_Errors"] = seg.get("errors") or []
        else:
            # Edited status but no segments — fall back to Agent-1 values
            df.at[idx, "Final_Target"] = df.at[idx, "Agent1_Edited_Target"]
            df.at[idx, "Final_Errors"] = df.at[idx, "Agent1_Errors"]

    else:
        # Rejected, unknown status, or error → discard Agent-1 results
        df.at[idx, "Final_Target"] = df.at[idx, "Target"]
        df.at[idx, "Final_Errors"] = []


# ---------------------------------------------------------------------------
# Async concurrent runners
# ---------------------------------------------------------------------------

async def run_agent1_async(
    df: pd.DataFrame,
    cfg: Any,
    runner: Callable,
    build_prompt: Callable,
    concurrency: int = 20,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    stop_event: Optional[asyncio.Event] = None,
    done_callback: Optional[Callable[[int], None]] = None,
) -> pd.DataFrame:
    """
    Run Agent 1 (error detection) concurrently over all rows in *df*.

    Args:
        df:                DataFrame with Segment ID / Source / Target / TB Matches.
        cfg:               TaskConfig (model, api_key, temp, system/prompt templates).
        runner:            Async LLM caller – get_claude_LQA / get_gpt_LQA / get_gemini_LQA.
        build_prompt:      Callable(row, cfg) -> {"system": str, "prompt": str}.
        concurrency:       Maximum simultaneous LLM requests.
        progress_callback: Optional callable(completed, total) for progress reporting.
        stop_event:        asyncio.Event — when set, pending rows are skipped gracefully.
        done_callback:     Called with segment_order (int) after each successful row,
                           used for Redis checkpoint writes.

    Returns:
        *df* with Agent1_* columns populated (modified in-place and returned).

    Raises:
        StopRequested:    If stop_event was set and processing was interrupted.
        ModelAuthFailure: If a non-retryable model auth/quota error is detected.
    """
    df = init_df_columns(df)

    total = len(df)
    if total == 0:
        logger.info("Agent1: empty DataFrame, nothing to process")
        return df

    sem = asyncio.Semaphore(concurrency)
    completed_count = 0
    start_time = time.time()
    model_auth_failure: Optional[ModelAuthFailure] = None

    async def _process_row(i: int):
        nonlocal completed_count, model_auth_failure

        # If a model failure was already detected, skip remaining rows
        if model_auth_failure is not None:
            return i, {"stopped": True}

        # If stop was requested, skip remaining rows (already-in-flight calls
        # will finish normally; newly acquired semaphore slots are no-ops)
        if stop_event is not None and stop_event.is_set():
            return i, {"stopped": True}

        async with sem:
            # Re-check inside semaphore in case flag was set while waiting
            if stop_event is not None and stop_event.is_set():
                return i, {"stopped": True}
            if model_auth_failure is not None:
                return i, {"stopped": True}

            row = df.iloc[i]
            prompt_parts = build_prompt(row, cfg)
            try:
                responses = await runner(
                    api_key=cfg.api_key,
                    llm_model=cfg.model,
                    temp=cfg.temp,
                    prompt_parts_list=[prompt_parts],
                )
                resp = responses[0] if responses else None
            except Exception as exc:
                err_type = _classify_llm_error(exc)
                if err_type == "model_auth_failure":
                    resp = {"error": str(exc), "error_type": "model_auth_failure"}
                else:
                    resp = {"error": str(exc)}

            completed_count += 1

            # Check stop flag every 50 completions (avoids excessive Redis calls)
            if stop_event is not None and completed_count % 50 == 0 and not stop_event.is_set():
                # done_callback is responsible for checking Redis and setting the event
                pass

            if completed_count % 20 == 0 or completed_count == total:
                elapsed = time.time() - start_time
                rate = completed_count / elapsed if elapsed > 0 else 0
                logger.info(
                    "Agent1: %d/%d (%d%%) – %.1f seg/s",
                    completed_count, total,
                    100 * completed_count // total,
                    rate,
                )
            if progress_callback:
                try:
                    progress_callback(completed_count, total)
                except Exception:
                    pass

            return i, resp

    tasks = [_process_row(i) for i in range(total)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    stopped = False
    for result in results:
        if isinstance(result, Exception):
            logger.error("Agent1 unhandled task exception: %s", result)
            continue
        idx, resp = result

        if isinstance(resp, dict) and resp.get("stopped"):
            stopped = True
            continue

        if isinstance(resp, dict) and resp.get("error_type") == "model_auth_failure":
            model_auth_failure = ModelAuthFailure(
                agent=1, model_name=cfg.model, error_msg=resp["error"]
            )
            stopped = True
            continue

        apply_agent1_result(df, idx, resp)

        # Notify caller of completed segment_order for checkpoint tracking
        if done_callback:
            try:
                seg_id = df.iloc[idx].get("Segment ID", idx)
                done_callback(int(seg_id))
            except Exception:
                pass

    success = (df["Agent1_Status"] == "Success").sum()
    errors = (df["Agent1_Status"] == "Error").sum()
    elapsed = time.time() - start_time
    logger.info(
        "Agent1 finished: %d success, %d errors, %d skipped in %.1f s",
        success, errors, (df["Agent1_Status"] == "").sum(), elapsed,
    )

    if model_auth_failure is not None:
        raise model_auth_failure

    if stopped and stop_event is not None and stop_event.is_set():
        raise StopRequested()

    return df


async def run_agent2_async(
    df: pd.DataFrame,
    cfg: Any,
    runner: Callable,
    build_prompt: Callable,
    concurrency: int = 20,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    stop_event: Optional[asyncio.Event] = None,
    done_callback: Optional[Callable[[int], None]] = None,
) -> pd.DataFrame:
    """
    Run Agent 2 (review) concurrently over all rows in *df*.

    *df* should already be filtered to only the rows that Agent 1 flagged
    as having errors (Agent1_Errors non-empty).

    Args:
        df:                DataFrame slice with Agent1_* columns already set.
        cfg:               TaskConfig for Agent-2.
        runner:            Async LLM caller.
        build_prompt:      Callable(row, cfg) -> {"system": str, "prompt": str}.
        concurrency:       Maximum simultaneous LLM requests.
        progress_callback: Optional callable(completed, total).
        stop_event:        asyncio.Event — when set, pending rows are skipped gracefully.
        done_callback:     Called with segment_order (int) after each row, for checkpointing.

    Returns:
        *df* with Agent2_* / Final_* columns populated (modified in-place, returned).

    Raises:
        StopRequested:    If stop_event was set and processing was interrupted.
        ModelAuthFailure: If a non-retryable model auth/quota error is detected.
    """
    total = len(df)
    if total == 0:
        logger.info("Agent2: no rows to review")
        return df

    sem = asyncio.Semaphore(concurrency)
    completed_count = 0
    start_time = time.time()
    model_auth_failure: Optional[ModelAuthFailure] = None

    async def _process_row(i: int):
        nonlocal completed_count, model_auth_failure

        if model_auth_failure is not None:
            return i, {"stopped": True}
        if stop_event is not None and stop_event.is_set():
            return i, {"stopped": True}

        async with sem:
            if stop_event is not None and stop_event.is_set():
                return i, {"stopped": True}
            if model_auth_failure is not None:
                return i, {"stopped": True}

            row = df.iloc[i]
            prompt_parts = build_prompt(row, cfg)
            try:
                responses = await runner(
                    api_key=cfg.api_key,
                    llm_model=cfg.model,
                    temp=cfg.temp,
                    prompt_parts_list=[prompt_parts],
                )
                resp = responses[0] if responses else None
            except Exception as exc:
                err_type = _classify_llm_error(exc)
                if err_type == "model_auth_failure":
                    resp = {"error": str(exc), "error_type": "model_auth_failure"}
                else:
                    resp = {"error": str(exc)}

            completed_count += 1
            if completed_count % 20 == 0 or completed_count == total:
                elapsed = time.time() - start_time
                rate = completed_count / elapsed if elapsed > 0 else 0
                logger.info(
                    "Agent2: %d/%d (%d%%) – %.1f seg/s",
                    completed_count, total,
                    100 * completed_count // total,
                    rate,
                )
            if progress_callback:
                try:
                    progress_callback(completed_count, total)
                except Exception:
                    pass

            return i, resp

    tasks = [_process_row(i) for i in range(total)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    stopped = False
    for result in results:
        if isinstance(result, Exception):
            logger.error("Agent2 unhandled task exception: %s", result)
            continue
        idx, resp = result

        if isinstance(resp, dict) and resp.get("stopped"):
            stopped = True
            continue

        if isinstance(resp, dict) and resp.get("error_type") == "model_auth_failure":
            model_auth_failure = ModelAuthFailure(
                agent=2, model_name=cfg.model, error_msg=resp["error"]
            )
            stopped = True
            continue

        apply_agent2_result(df, idx, resp)

        if done_callback:
            try:
                seg_id = df.iloc[idx].get("Segment ID", idx)
                done_callback(int(seg_id))
            except Exception:
                pass

    accepted = (df["Agent2_Status"] == "Accepted").sum()
    edited = (df["Agent2_Status"] == "Edited").sum()
    rejected = (df["Agent2_Status"] == "Rejected").sum()
    errors = (df["Agent2_Status"] == "Error").sum()
    elapsed = time.time() - start_time
    logger.info(
        "Agent2 finished: %d accepted, %d edited, %d rejected, %d errors, %d skipped in %.1f s",
        accepted, edited, rejected, errors, (df["Agent2_Status"] == "").sum(), elapsed,
    )

    if model_auth_failure is not None:
        raise model_auth_failure

    if stopped and stop_event is not None and stop_event.is_set():
        raise StopRequested()

    return df
