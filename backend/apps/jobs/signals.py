from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
import logging
import pandas as pd
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.core.files.storage import default_storage
from pathlib import Path
from .models import Job

from apps.jobs.models import Job
from apps.lqa.tasks import send_job_assignment_email
from apps.jobs.tasks import enqueue_term_base_matching


def _stage_key_for_current(job: Job) -> str:
    mapping = {
        "reviewer1": "reviewer_1",
        "Reviewer 1": "reviewer_1",
        "reviewer_1": "reviewer_1",
        "translator": "translator",
        "reviewer2": "reviewer_2",
        "review2": "reviewer_2",
        "arbitrator": "arbitrator",
    }
    return mapping.get(job.stages, job.stages)


@receiver(pre_save, sender=Job)
def capture_previous_status(sender, instance: Job, **kwargs):
    if not instance.pk:
        instance._prev_statuses = None
        instance._prev_term_base_id = None
        return
    try:
        prev = Job.objects.get(pk=instance.pk)
        instance._prev_statuses = {
            "reviewer_1": prev.reviewer_1_status,
            "translator": prev.translator_status,
            "reviewer_2": prev.reviewer_2_status,
            "arbitrator": prev.arbitrator_status,
        }
        instance._prev_term_base_id = prev.term_base_id
    except Job.DoesNotExist:
        instance._prev_statuses = None
        instance._prev_term_base_id = None


@receiver(post_save, sender=Job)
def notify_on_assigned(sender, instance: Job, created, **kwargs):
    prev = getattr(instance, "_prev_statuses", None)
    if prev is None:
        return
    transitions = []
    if (
        prev.get("reviewer_1") != instance.reviewer_1_status
        and instance.reviewer_1_status == "assigned"
        and instance.reviewer
    ):
        transitions.append(("reviewer_1", instance.reviewer.id))
    if (
        prev.get("translator") != instance.translator_status
        and instance.translator_status == "assigned"
        and instance.translator
    ):
        transitions.append(("translator", instance.translator.id))
    if (
        prev.get("reviewer_2") != instance.reviewer_2_status
        and instance.reviewer_2_status == "assigned"
        and instance.reviewer
    ):
        transitions.append(("reviewer_2", instance.reviewer.id))
    if (
        prev.get("arbitrator") != instance.arbitrator_status
        and instance.arbitrator_status == "assigned"
        and instance.arbitrator
    ):
        transitions.append(("arbitrator", instance.arbitrator.id))

    for role_key, assignee_id in transitions:
        send_job_assignment_email.delay(instance.id, role_key, assignee_id)


logger = logging.getLogger(__name__)


@receiver(post_save, sender=Job)
def trigger_term_base_matching_on_change(sender, instance: Job, created, **kwargs):
    """Re-run term base matching whenever term_base_id is assigned or changed."""
    if created:
        return  # creation path already handled in calculate_word_count

    prev_tb_id = getattr(instance, "_prev_term_base_id", None)
    new_tb_id = instance.term_base_id

    # Only act when term_base_id actually changed to a new value
    if not new_tb_id or new_tb_id == prev_tb_id:
        return

    if not instance.file_upload or not instance.source_column:
        logger.info(
            f"TB matching skipped on term_base change for job {instance.id}: "
            f"missing file_upload or source_column"
        )
        return

    # Clear any existing matches so the new term base is matched fresh
    if prev_tb_id:
        from apps.term_base.models import TermBaseMatch
        deleted_count, _ = TermBaseMatch.objects.filter(
            job_id=instance.id, is_deleted=False
        ).update(is_deleted=True), None
        logger.info(
            f"Cleared existing TB matches for job {instance.id} "
            f"(term base changed from {prev_tb_id} to {new_tb_id})"
        )

    try:
        enqueued = enqueue_term_base_matching(instance.id)
        if enqueued:
            logger.info(
                f"Queued TB matching for job {instance.id} "
                f"(term_base_id changed: {prev_tb_id} → {new_tb_id})"
            )
    except Exception as e:
        logger.error(
            f"Failed to enqueue TB matching for job {instance.id} "
            f"on term_base change: {e}"
        )


@receiver(post_save, sender=Job)
def calculate_word_count(sender, instance, created, **kwargs):
    """
    Signal to calculate total word count after job creation
    """
    logger.info(
        f"Signal triggered for job {instance.name} (created={created}, file_upload={instance.file_upload}, source_column={instance.source_column})"
    )

    if (created or not instance.total_words_count) and instance.file_upload and instance.source_column:
        # Only gate AI when a term base is selected
        if instance.term_base_id:
            # Mark AI processing as getting_ready until TB matching is queued
            try:
                if instance.ai_processing_status != "getting_ready":
                    Job.objects.filter(id=instance.id).update(
                        ai_processing_status="getting_ready"
                    )
            except Exception:
                pass
        logger.info(f"Starting word count calculation for job {instance.name}")
        try:
            if not instance.file_upload.file_source:
                logger.warning(
                    f"File upload has no file_source for job {instance.name}"
                )
                Job.objects.filter(id=instance.id).update(status="pending")
                return

            # Get the file path
            file_path = default_storage.path(instance.file_upload.file_source.name)

            # Check if file exists on disk
            if not Path(file_path).exists():
                logger.warning(f"File does not exist on disk: {file_path}")
                Job.objects.filter(id=instance.id).update(status="pending")
                return

            file_type = Path(instance.file_upload.file_name).suffix.lower()

            # Helper function to filter dataframe by row range, percentage, or word count
            def filter_by_row_range(df, job_instance):
                """Filter dataframe based on job segment selection settings."""
                initial_row = getattr(job_instance, 'initial_row_number', 0) or 0
                final_row = getattr(job_instance, 'final_row_number', 0) or 0
                percentage = getattr(job_instance, 'percentage', 0) or 0
                number_of_words = getattr(job_instance, 'number_of_words', 0) or 0

                # Priority 1: Row range filtering
                if initial_row > 0 and final_row > 0 and final_row >= initial_row:
                    start_idx = initial_row - 1
                    end_idx = final_row

                    start_idx = max(0, start_idx)
                    end_idx = min(len(df), end_idx)

                    logger.info(
                        f"Filtering rows {initial_row} to {final_row} (indices {start_idx} to {end_idx}) for word count"
                    )
                    return df.iloc[start_idx:end_idx]

                # Priority 2: Percentage filtering
                if percentage > 0:
                    total_rows = len(df)
                    num_rows = max(1, int(round(total_rows * percentage / 100)))
                    logger.info(
                        f"Filtering by {percentage}% = {num_rows} of {total_rows} rows for word count"
                    )
                    return df.iloc[:num_rows]

                # Priority 3: Word count filtering
                if number_of_words > 0:
                    source_column = getattr(job_instance, 'source_column', None)
                    if not source_column or source_column not in df.columns:
                        source_candidates = ["Source", "source", "source_text", "Source Text"]
                        source_column = next(
                            (col for col in source_candidates if col in df.columns), None
                        )
                    if source_column:
                        cumulative_words = 0
                        cutoff_index = len(df)
                        for idx in range(len(df)):
                            cell_value = df.iloc[idx][source_column] if source_column in df.columns else ""
                            word_count = len(str(cell_value).split()) if pd.notna(cell_value) else 0
                            cumulative_words += word_count
                            if cumulative_words >= number_of_words:
                                cutoff_index = idx + 1
                                break
                        logger.info(
                            f"Filtering by word count limit {number_of_words}, selected {cutoff_index} rows for word count"
                        )
                        return df.iloc[:cutoff_index]

                # Return all rows if no filter specified
                return df

            # Use the same approach as LQA processors
            if file_type in [".xlsx", ".xls"]:
                try:
                    # Use the same parsing logic as xlsx.py processor
                    df_raw = pd.read_excel(file_path, dtype=str)
                    col_map = {c.strip(): c for c in df_raw.columns}
                    try:
                        # Use the source_column from the job model
                        src_col = col_map[instance.source_column.strip()]
                    except KeyError:
                        logger.warning(
                            f"Source column '{instance.source_column}' not found in Excel file"
                        )
                        Job.objects.filter(id=instance.id).update(status="pending")
                        return

                    # Filter by row range if initial_row_number and final_row_number are set
                    df_filtered = filter_by_row_range(df_raw, instance)

                    # Calculate word count from the source column specified in the job
                    word_count = (
                        df_filtered[src_col]
                        .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                        .sum()
                    )
                except Exception as e:
                    logger.error(f"Error reading Excel file: {str(e)}")
                    Job.objects.filter(id=instance.id).update(status="pending")
                    return

            elif file_type in [".csv", ".tsv"]:
                try:
                    # Use the same parsing logic as csv.py processor
                    delimiter = "\t" if file_type == ".tsv" else ","
                    df_raw = pd.read_csv(file_path, delimiter=delimiter, dtype=str)
                    col_map = {c.strip(): c for c in df_raw.columns}
                    try:
                        # Use the source_column from the job model
                        src_col = col_map[instance.source_column.strip()]
                    except KeyError:
                        logger.warning(
                            f"Source column '{instance.source_column}' not found in CSV file"
                        )
                        Job.objects.filter(id=instance.id).update(status="pending")
                        return

                    # Filter by row range if initial_row_number and final_row_number are set
                    df_filtered = filter_by_row_range(df_raw, instance)

                    # Calculate word count from the source column specified in the job
                    word_count = (
                        df_filtered[src_col]
                        .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                        .sum()
                    )
                except Exception as e:
                    logger.error(f"Error reading CSV file: {str(e)}")
                    Job.objects.filter(id=instance.id).update(status="pending")
                    return

            elif file_type in [".xliff", ".xlf", ".mqxliff", ".sdlxliff", ".mxliff", ".xtmxliff"]:
                try:
                    # Use FileParserService for XLIFF files
                    from apps.lqa.services.file_parser_service import FileParserService

                    file_type_map = {
                        ".xliff": "xliff",
                        ".xlf": "xliff",
                        ".mqxliff": "mqxliff",
                        ".sdlxliff": "sdlxliff",
                        ".mxliff": "mxliff",
                        ".xtmxliff": "xtmxliff",
                    }
                    xliff_type = file_type_map.get(file_type)
                    if xliff_type:
                        parse_file, _, _ = FileParserService.get_file_processor(xliff_type)
                        df_raw = parse_file(file_path)
                        
                        # Filter by row range if initial_row_number and final_row_number are set
                        df_filtered = filter_by_row_range(df_raw, instance)
                        
                        # Calculate word count from the Source column (XLIFF files use "Source" column)
                        if "Source" in df_filtered.columns:
                            word_count = (
                                df_filtered["Source"]
                                .apply(lambda x: len(str(x).split()) if pd.notna(x) else 0)
                                .sum()
                            )
                        else:
                            logger.warning(
                                f"Source column not found in XLIFF file for job {instance.name}"
                            )
                            Job.objects.filter(id=instance.id).update(status="pending")
                            return
                    else:
                        logger.warning(f"Unsupported XLIFF file type for word count: {file_type}")
                        Job.objects.filter(id=instance.id).update(status="pending")
                        return
                except Exception as e:
                    logger.error(f"Error reading XLIFF file: {str(e)}")
                    Job.objects.filter(id=instance.id).update(status="pending")
                    return

            else:
                logger.warning(f"Unsupported file type for word count: {file_type}")
                Job.objects.filter(id=instance.id).update(status="pending")
                return

            # Update the job with word count and set status to pending
            Job.objects.filter(id=instance.id).update(
                total_words_count=word_count, status="pending"
            )

            logger.info(
                f"Word count calculated for job {instance.name}: {word_count} words from source column '{instance.source_column}'"
            )

            # Trigger TB matching asynchronously when prerequisites exist.
            #
            # IMPORTANT: when a term base IS attached we deliberately leave
            # ``ai_processing_status`` as "getting_ready" until the TB-matching
            # Celery task actually finishes (it flips the status to "pending"
            # at the very end of ``run_term_base_matching``). This makes
            # TB → AI ordering structurally guaranteed: the queue add-job
            # validation already excludes "getting_ready", so users physically
            # cannot start AI processing while TB matching is still pending.
            #
            # When NO term base is attached, fall through to set "pending"
            # like before so the job is immediately AI-eligible.
            tb_enqueued = False
            try:
                if instance.term_base_id:
                    tb_enqueued = bool(enqueue_term_base_matching(instance.id))
                    if tb_enqueued:
                        logger.info(
                            f"Queued term base matching for job {instance.id} — "
                            f"job remains in 'getting_ready' until TB completes"
                        )
            except Exception as e:
                logger.error(
                    f"Failed to enqueue TB matching for job {instance.id}: {str(e)}"
                )

            if not instance.term_base_id:
                # No TB → AI is eligible immediately
                try:
                    Job.objects.filter(id=instance.id).update(
                        ai_processing_status="pending"
                    )
                except Exception:
                    pass
            elif not tb_enqueued:
                # TB was attached but enqueue failed (or was deduped because
                # an earlier dispatch is still pending). Don't strand the job
                # in "getting_ready" forever — let it through; the next
                # dispatcher (or QueueService.add_jobs_to_queue's chain
                # fallback) will pick up TB matching.
                try:
                    Job.objects.filter(id=instance.id).update(
                        ai_processing_status="pending"
                    )
                except Exception:
                    pass

        except Exception as e:
            logger.error(
                f"Error calculating word count for job {instance.name}: {str(e)}"
            )
            # Set status to pending even if word count calculation fails
            # Word count is not critical for job processing
            Job.objects.filter(id=instance.id).update(status="pending")
    else:
        logger.info(
            f"Signal conditions not met for job {instance.name}: created={created}, has_file_upload={bool(instance.file_upload)}, has_source_column={bool(instance.source_column)}"
        )
