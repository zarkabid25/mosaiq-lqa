# LQA Services Package

# Import tasks to ensure they are registered with Celery
from .large_file_upload_service import process_translation_file_task
