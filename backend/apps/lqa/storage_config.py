"""
Storage Configuration for LQA Large File Uploads
Configurable storage backends for local filesystem and cloud storage (Azure S3)
"""

from django.conf import settings
from typing import Dict, Any


class StorageConfig:
    """Configuration for storage backends"""

    # Storage backend types
    LOCAL = "local"
    AZURE_S3 = "azure_s3"

    @classmethod
    def get_storage_type(cls) -> str:
        """Get the configured storage type"""
        return getattr(settings, "LQA_STORAGE_BACKEND", cls.LOCAL).lower()

    @classmethod
    def get_local_config(cls) -> Dict[str, Any]:
        """Get local storage configuration"""
        return {
            "upload_dir": getattr(settings, "LQA_LOCAL_UPLOAD_DIR", "lqa_uploads/"),
            "max_file_size": getattr(
                settings, "LQA_MAX_FILE_SIZE", 2 * 1024 * 1024 * 1024
            ),  # 2GB
            "allowed_extensions": getattr(
                settings,
                "LQA_ALLOWED_EXTENSIONS",
                [".mqxliff", ".mxliff", ".sdlxliff", ".xliff", ".xtmxliff", ".xlsx", ".csv", ".tsv"],
            ),
        }

    @classmethod
    def get_azure_config(cls) -> Dict[str, Any]:
        """Get Azure S3 storage configuration"""
        return {
            "connection_string": getattr(
                settings, "AZURE_STORAGE_CONNECTION_STRING", None
            ),
            "account_name": getattr(settings, "AZURE_STORAGE_ACCOUNT_NAME", None),
            "account_key": getattr(settings, "AZURE_STORAGE_ACCOUNT_KEY", None),
            "container_name": getattr(
                settings, "AZURE_STORAGE_CONTAINER", "lqa-uploads"
            ),
            "sas_token_expiry": getattr(
                settings, "AZURE_SAS_TOKEN_EXPIRY", 3600
            ),  # 1 hour
            "max_file_size": getattr(
                settings, "LQA_MAX_FILE_SIZE", 2 * 1024 * 1024 * 1024
            ),  # 2GB
            "allowed_extensions": getattr(
                settings,
                "LQA_ALLOWED_EXTENSIONS",
                [".mqxliff", ".mxliff", ".sdlxliff", ".xliff", ".xtmxliff", ".xlsx", ".csv", ".tsv"],
            ),
        }

    @classmethod
    def is_azure_enabled(cls) -> bool:
        """Check if Azure S3 storage is enabled and configured"""
        if cls.get_storage_type() != cls.AZURE_S3:
            return False

        azure_config = cls.get_azure_config()
        return azure_config["connection_string"] is not None or (
            azure_config["account_name"] is not None
            and azure_config["account_key"] is not None
        )

    @classmethod
    def get_current_config(cls) -> Dict[str, Any]:
        """Get current storage configuration"""
        storage_type = cls.get_storage_type()

        if storage_type == cls.AZURE_S3:
            return cls.get_azure_config()
        else:
            return cls.get_local_config()


# Example settings for Django settings.py
"""
# LQA Storage Configuration
LQA_STORAGE_BACKEND = 'local'  # or 'azure_s3'

# Local Storage Settings
LQA_LOCAL_UPLOAD_DIR = 'lqa_uploads/'
LQA_MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # 2GB
LQA_ALLOWED_EXTENSIONS = ['.mqxliff', '.mxliff', '.sdlxliff', '.xliff', '.xtmxliff', '.xlsx', '.csv', '.tsv']

# Azure S3 Storage Settings (for future use)
AZURE_STORAGE_CONNECTION_STRING = 'your_connection_string_here'
AZURE_STORAGE_ACCOUNT_NAME = 'your_account_name'
AZURE_STORAGE_ACCOUNT_KEY = 'your_account_key'
AZURE_STORAGE_CONTAINER = 'lqa-uploads'
AZURE_SAS_TOKEN_EXPIRY = 3600  # 1 hour
"""
