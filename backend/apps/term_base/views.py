"""
Consolidated Views for Term_Base App
"""

# === From TermBaseByClientAPIView.py ===

# views/TermBaseByClientAPIView.py

import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from apps.term_base.models import TermBaseConfig
from apps.clients.models import ClientProfile
from apps.common.utils.response import ResponseBuilder

logger = logging.getLogger(__name__)


class TermBaseByClientAPIView(APIView):
    """
    API endpoint to list all term bases for a specific client
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Get Term Bases by Client ID",
        operation_description="""
        Get all term bases for a specific client.
        
        **Parameters:**
        - client_id: ID of the client (path parameter)
        
        **Returns:**
        - List of all term bases associated with the client
        - Each term base includes: id, name, source/target languages, processing status, created date
        """,
        responses={
            200: openapi.Response(
                description="Term bases retrieved successfully (returns empty list if no term bases found)",
                examples={
                    "application/json": {
                        "success": True,
                        "message": "Term bases retrieved successfully",
                        "data": {
                            "client_id": 1,
                            "client_name": "Acme Corp",
                            "term_bases": [
                                {
                                    "id": 1,
                                    "name": "Technical Terms EN-FR",
                                    "source_language": {
                                        "id": 21,
                                        "code": "en-US",
                                        "name": "English (US)",
                                    },
                                    "target_language": {
                                        "id": 7,
                                        "code": "fr-FR",
                                        "name": "French (France)",
                                    },
                                    "is_processed": True,
                                    "is_saved": True,
                                    "file_name": "terms_v1.xlsx",
                                    "file_path": "/uploads/term_bases/terms_v1.xlsx",
                                    "total_entries": 150,
                                    "src_header": "Source Term",
                                    "trg_header": "Target Term",
                                    "created_by": "user@example.com",
                                    "created_at": "2024-01-15T10:30:00Z",
                                    "updated_at": "2024-01-15T10:35:00Z",
                                }
                            ],
                            "count": 1,
                        },
                    },
                    "application/json (no results)": {
                        "success": True,
                        "message": "No term bases found for this client",
                        "data": {
                            "client_id": 1,
                            "client_name": "Acme Corp",
                            "term_bases": [],
                            "count": 0,
                        },
                    },
                },
            ),
            404: openapi.Response(description="Client not found"),
            401: openapi.Response(description="Authentication required"),
            500: openapi.Response(description="Internal server error"),
        },
    )
    def get(self, request, client_id):
        """
        Get all term bases for a specific client

        Path Parameters:
        - client_id: ID of the client
        """
        try:
            # Validate client exists - handle gracefully
            try:
                client = ClientProfile.objects.get(id=client_id)
            except ClientProfile.DoesNotExist:
                return ResponseBuilder.error(
                    message=f"Client with ID {client_id} not found",
                    status_code=status.HTTP_200_OK,
                ).to_response()

            # Get all term bases for this client
            term_bases = (
                TermBaseConfig.objects.filter(client_id=client_id)
                .select_related("source_language", "target_language", "created_by")
                .order_by("-created_at")
            )

            # Serialize the data
            term_bases_data = []
            for tb in term_bases:
                try:
                    # Count entries if available
                    entry_count = (
                        tb.entries.filter(is_active=True).count()
                        if hasattr(tb, "entries")
                        else 0
                    )

                    # Get dataframe backup count if available
                    if not entry_count and tb.dataframe_backup:
                        entry_count = (
                            len(tb.dataframe_backup)
                            if isinstance(tb.dataframe_backup, list)
                            else 0
                        )

                    term_base_data = {
                        "id": tb.id,
                        "name": tb.name,
                        "source_language": (
                            {
                                "id": tb.source_language.id,
                                "code": tb.source_language.code,
                                "name": tb.source_language.name,
                            }
                            if tb.source_language
                            else None
                        ),
                        "target_language": (
                            {
                                "id": tb.target_language.id,
                                "code": tb.target_language.code,
                                "name": tb.target_language.name,
                            }
                            if tb.target_language
                            else None
                        ),
                        "is_processed": tb.is_processed,
                        "is_saved": tb.is_saved,
                        # File source information
                        "file_name": tb.file_name,
                        "file_path": tb.file_path,
                        "total_entries": entry_count,
                        # Column mapping information
                        "src_header": tb.src_header,
                        "trg_header": tb.trg_header,
                        "created_by": tb.created_by.email if tb.created_by else None,
                        "created_at": (
                            tb.created_at.isoformat() if tb.created_at else None
                        ),
                        "updated_at": (
                            tb.updated_at.isoformat() if tb.updated_at else None
                        ),
                    }

                    # Only include processing error if it exists
                    if tb.processing_error:
                        term_base_data["processing_error"] = tb.processing_error

                    term_bases_data.append(term_base_data)
                except Exception as tb_error:
                    # Log error for individual term base but continue processing others
                    logger.warning(
                        f"Error processing term base {tb.id} for client {client_id}: {str(tb_error)}"
                    )
                    continue

            logger.info(
                f"Retrieved {len(term_bases_data)} term bases for client {client_id}"
            )

            # Return success response even if no term bases found (empty list)
            return ResponseBuilder.success(
                data={
                    "client_id": client.id,
                    "client_name": (
                        client.client.name if hasattr(client, "client") else str(client)
                    ),
                    "term_bases": term_bases_data,
                    "count": len(term_bases_data),
                },
                message=(
                    "Term bases retrieved successfully"
                    if term_bases_data
                    else "No term bases found for this client"
                ),
                status_code=status.HTTP_200_OK,
            ).to_response()

        except Exception as e:
            logger.error(
                f"Error retrieving term bases for client {client_id}: {str(e)}",
                exc_info=True,
            )
            return ResponseBuilder.error(
                message="An error occurred while retrieving term bases. Please try again later.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()


# === From TermBaseDataDisplayAPIView.py ===

import logging
import pandas as pd
from pathlib import Path

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from apps.term_base.models import TermBaseConfig, TermBaseEntry

logger = logging.getLogger(__name__)


class TermBaseDataDisplayAPIView(APIView):
    """Display term base data in source/target format"""

    permission_classes = [IsAuthenticated]

    def _read_data_from_file(self, term_base):
        """Lazy-materialize ``dataframe_backup`` from the uploaded file."""
        try:
            term_base.rebuild_dataframe_backup()
        except ValueError as e:
            logger.warning(f"Cannot rebuild TB {term_base.id} backup: {e}")
            return []
        except Exception as e:
            logger.error(
                f"Error reading file for term base {term_base.id}: {e}", exc_info=True
            )
            return []
        return term_base.dataframe_backup or []

    @swagger_auto_schema(
        operation_summary="Display term base data in source/target format",
        operation_description="Returns paginated term base entries with source and target terms for display purposes",
        manual_parameters=[
            openapi.Parameter(
                "term_base_id",
                openapi.IN_PATH,
                description="Term Base ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number (default: 1)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Number of items per page (default: 10, max: 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Case-insensitive search text to filter results",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "column",
                openapi.IN_QUERY,
                description="Which column to search (source or target)",
                type=openapi.TYPE_STRING,
                enum=["source", "target"],
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Term base data",
                examples={
                    "application/json": {
                        "term_base_id": 1,
                        "name": "en-US_fr_v1",
                        "source_language": "en-US",
                        "target_language": "fr",
                        "file_name": "glossary.xlsx",
                        "file_path": "/uploads/term_bases/glossary.xlsx",
                        "src_header": "Source Term",
                        "trg_header": "Target Term",
                        "total_entries": 150,
                        "page": 1,
                        "page_size": 10,
                        "total_pages": 15,
                        "has_next": True,
                        "has_previous": False,
                        "data": [{"id": 0, "source": "hello", "target": "bonjour"}],
                    }
                },
            ),
            404: openapi.Response(description="Term base not found"),
        },
        tags=["term-base"],
    )
    def get(self, request, term_base_id: int):
        """Get term base data in source/target format with pagination"""
        term_base = get_object_or_404(TermBaseConfig, id=term_base_id)

        # Get data from dataframe_backup or read from file
        dataframe_backup = term_base.dataframe_backup
        
        # If dataframe_backup is empty, try to read from file
        if not dataframe_backup and term_base.file_path and term_base.src_header and term_base.trg_header:
            dataframe_backup = self._read_data_from_file(term_base)
        
        # Parse dataframe_backup into structured format
        # dataframe_backup format: [{"source": "target"}, {"source2": "target2"}, ...]
        data = []
        if dataframe_backup:
            for idx, item in enumerate(dataframe_backup):
                if isinstance(item, dict):
                    # Each item is a dict with one key-value pair (source: target)
                    for source, target in item.items():
                        data.append(
                            {
                                "id": idx,  # Use index as ID for updates
                                "source": source,
                                "target": target,
                            }
                        )

        # Apply optional search filtering
        search_query = request.query_params.get("search", "").strip()
        search_column = request.query_params.get("column", "").strip().lower()

        if search_query:
            valid_columns = {"source", "target"}
            if search_column not in valid_columns:
                return Response(
                    {
                        "detail": "Invalid column parameter. Use 'source' or 'target' when applying a search filter."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            lowered_query = search_query.lower()
            data = [
                entry
                for entry in data
                if lowered_query in (entry.get(search_column, "") or "").lower()
            ]

        # Pagination
        total_entries = len(data)
        
        try:
            page = int(request.query_params.get("page", 1))
            if page < 1:
                page = 1
        except (ValueError, TypeError):
            page = 1
        
        try:
            page_size = int(request.query_params.get("page_size", 10))
            if page_size < 1:
                page_size = 10
            elif page_size > 100:
                page_size = 100  # Max 100 items per page
        except (ValueError, TypeError):
            page_size = 10
        
        # Calculate pagination
        total_pages = (total_entries + page_size - 1) // page_size if total_entries > 0 else 1
        start_index = (page - 1) * page_size
        end_index = start_index + page_size
        
        # Slice the data for current page
        paginated_data = data[start_index:end_index]

        # Build response with metadata
        return Response(
            {
                "term_base_id": term_base.id,
                "name": term_base.name,
                "source_language": (
                    term_base.source_language.code
                    if term_base.source_language
                    else None
                ),
                "target_language": (
                    term_base.target_language.code
                    if term_base.target_language
                    else None
                ),
                # File source information
                "file_name": term_base.file_name,
                "file_path": term_base.file_path,
                # Column mapping information
                "src_header": term_base.src_header,
                "trg_header": term_base.trg_header,
                # Pagination info
                "total_entries": total_entries,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1,
                "data": paginated_data,  # Paginated source/target pairs
            }
        )


# === From TermBaseDeleteAPIView.py ===

"""
Term Base Delete API View
Handles deletion of term base configurations
"""

import logging
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.core.files.storage import default_storage
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from apps.term_base.models import TermBaseConfig
from apps.common.utils.response import ResponseBuilder
from apps.common.decorators.response import handle_exceptions, log_api_call

logger = logging.getLogger(__name__)


class TermBaseDeleteAPIView(APIView):
    """
    API view to delete a term base configuration
    """

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Delete Term Base",
        operation_description="Deletes term base configuration, all entries, and physical file. This action is irreversible.",
        manual_parameters=[
            openapi.Parameter(
                "term_base_id",
                openapi.IN_PATH,
                description="ID of the term base to delete",
                type=openapi.TYPE_INTEGER,
                required=True,
            )
        ],
        responses={
            200: "Term base deleted successfully",
            404: "Term base not found",
            500: "Internal server error",
        },
        tags=["term-base"],
    )
    @handle_exceptions("Failed to delete term base")
    @log_api_call()
    def delete(self, request, term_base_id):
        """
        Delete a term base configuration

        Args:
            term_base_id: ID of the term base to delete

        Returns:
            Response with deletion confirmation
        """
        try:
            # Get the term base
            term_base = get_object_or_404(TermBaseConfig, id=term_base_id)

            # Store info for response
            term_base_name = term_base.name
            term_base_file_path = term_base.file_path
            entries_count = term_base.entries.count()

            logger.info(
                f"Attempting to delete term base: {term_base_name} (ID: {term_base_id})"
            )

            # Delete the physical file if it exists
            file_deleted = False
            if term_base_file_path:
                try:
                    if default_storage.exists(term_base_file_path):
                        default_storage.delete(term_base_file_path)
                        file_deleted = True
                        logger.info(f"Deleted file: {term_base_file_path}")
                    else:
                        logger.warning(
                            f"File not found in storage: {term_base_file_path}"
                        )
                except Exception as e:
                    logger.error(f"Error deleting file {term_base_file_path}: {str(e)}")
                    # Continue with database deletion even if file deletion fails

            # Delete the term base (this will cascade delete all entries)
            term_base.delete()

            logger.info(
                f"Successfully deleted term base {term_base_name} (ID: {term_base_id}) with {entries_count} entries"
            )

            return ResponseBuilder.success(
                data={
                    "term_base_id": term_base_id,
                    "term_base_name": term_base_name,
                    "deleted_entries_count": entries_count,
                    "file_deleted": file_deleted,
                },
                message="Term base deleted successfully",
            ).to_response()

        except Exception as e:
            logger.error(f"Error deleting term base {term_base_id}: {str(e)}")
            raise


# === From TermBaseEntryManagementAPIView.py ===

from django.shortcuts import get_object_or_404
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.term_base.models import TermBaseConfig
from apps.term_base.serializers import (
    TermBaseEntryCreateSerializer,
    TermBaseEntrySerializer,
)


class TermBaseDataUpdateAPIView(APIView):
    """Update or delete entries in dataframe_backup"""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Update a term base entry in dataframe_backup",
        operation_description="Update source/target pair at specific index in dataframe_backup",
        manual_parameters=[
            openapi.Parameter(
                "term_base_id",
                openapi.IN_PATH,
                description="Term Base ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "index",
                openapi.IN_PATH,
                description="Entry index",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "source": openapi.Schema(
                    type=openapi.TYPE_STRING, description="Source term"
                ),
                "target": openapi.Schema(
                    type=openapi.TYPE_STRING, description="Target term"
                ),
            },
            required=["source", "target"],
        ),
        responses={
            200: openapi.Response(description="Entry updated"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Term base or index not found"),
        },
        tags=["term-base"],
    )
    def patch(self, request, term_base_id: int, index: int):
        """Update entry at specific index in dataframe_backup"""
        term_base = get_object_or_404(TermBaseConfig, id=term_base_id)

        if not term_base.dataframe_backup or index >= len(term_base.dataframe_backup):
            return Response(
                {"error": "Invalid index or no data available"},
                status=status.HTTP_404_NOT_FOUND,
            )

        source = request.data.get("source")
        target = request.data.get("target")

        if not source or not target:
            return Response(
                {"error": "source and target are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update the entry at index
        term_base.dataframe_backup[index] = {source: target}
        term_base.save(update_fields=["dataframe_backup", "updated_at"])

        return Response(
            {
                "message": "Entry updated successfully",
                "index": index,
                "source": source,
                "target": target,
            }
        )

    @swagger_auto_schema(
        operation_summary="Delete entry from dataframe_backup",
        operation_description="""
        Remove entry from dataframe_backup by index or by source/target values.
        
        **Note:** When you delete an entry, all subsequent indices shift down by 1.
        If you need to delete multiple entries, either:
        1. Delete from highest index to lowest
        2. Pass source/target in request body to find by values instead of index
        3. Use bulk delete endpoint
        """,
        manual_parameters=[
            openapi.Parameter(
                "term_base_id",
                openapi.IN_PATH,
                description="Term Base ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "index",
                openapi.IN_PATH,
                description="Entry index",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "source": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Source term (optional - used as fallback if index is invalid)",
                ),
                "target": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Target term (optional - used as fallback if index is invalid)",
                ),
            },
            required=[],
        ),
        responses={
            200: openapi.Response(description="Entry deleted"),
            404: openapi.Response(description="Term base or entry not found"),
        },
        tags=["term-base"],
    )
    def delete(self, request, term_base_id: int, index: int):
        """Delete entry by index, or by source/target if index is invalid"""
        term_base = get_object_or_404(TermBaseConfig, id=term_base_id)

        if not term_base.dataframe_backup:
            return Response(
                {"error": "No data available in this term base"},
                status=status.HTTP_404_NOT_FOUND,
            )

        total_entries = len(term_base.dataframe_backup)
        
        # If index is valid, delete by index
        if index < total_entries:
            deleted_item = term_base.dataframe_backup.pop(index)
            term_base.save(update_fields=["dataframe_backup", "updated_at"])
            
            return Response(
                {
                    "message": "Entry deleted successfully",
                    "deleted_index": index,
                    "deleted_item": deleted_item,
                    "remaining_entries": len(term_base.dataframe_backup),
                }
            )
        
        # Index is out of bounds - try to find by source/target values
        source = request.data.get("source")
        target = request.data.get("target")
        
        if source and target:
            # Search for entry by source/target values
            for idx, item in enumerate(term_base.dataframe_backup):
                if isinstance(item, dict):
                    for src, trg in item.items():
                        if src == source and trg == target:
                            # Found the entry, delete it
                            deleted_item = term_base.dataframe_backup.pop(idx)
                            term_base.save(update_fields=["dataframe_backup", "updated_at"])
                            
                            return Response(
                                {
                                    "message": "Entry deleted successfully (found by source/target values)",
                                    "deleted_index": idx,
                                    "original_requested_index": index,
                                    "deleted_item": deleted_item,
                                    "remaining_entries": len(term_base.dataframe_backup),
                                    "note": "Index was out of bounds, entry was found by source/target values",
                                }
                            )
            
            # Entry not found by values either
            return Response(
                {
                    "error": f"Entry not found. Index {index} is out of bounds (max: {total_entries - 1}), and no entry matches source='{source}', target='{target}'",
                    "hint": "Indices shift after deletion. Refresh data to get updated indices.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        
        # No source/target provided and index is invalid
        return Response(
            {
                "error": f"Invalid index {index}. Valid range: 0-{total_entries - 1}",
                "hint": "Indices shift after deletion. Either refresh data to get updated indices, or pass 'source' and 'target' in request body to delete by values.",
                "total_entries": total_entries,
            },
            status=status.HTTP_404_NOT_FOUND,
        )


class TermBaseDataBulkAPIView(APIView):
    """Add or bulk delete term base entries"""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Bulk delete term base entries",
        operation_description="""
        Delete multiple entries by indices in a single request.
        Indices are automatically sorted in descending order to avoid shift issues.
        """,
        manual_parameters=[
            openapi.Parameter(
                "term_base_id",
                openapi.IN_PATH,
                description="Term Base ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "indices": openapi.Schema(
                    type=openapi.TYPE_ARRAY,
                    items=openapi.Schema(type=openapi.TYPE_INTEGER),
                    description="List of indices to delete",
                ),
            },
            required=["indices"],
        ),
        responses={
            200: openapi.Response(description="Entries deleted successfully"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Term base not found"),
        },
        tags=["term-base"],
    )
    def delete(self, request, term_base_id: int):
        """Bulk delete entries from dataframe_backup"""
        term_base = get_object_or_404(TermBaseConfig, id=term_base_id)
        
        indices = request.data.get("indices", [])
        
        if not indices or not isinstance(indices, list):
            return Response(
                {"error": "indices must be a non-empty list of integers"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        if not term_base.dataframe_backup:
            return Response(
                {"error": "No data available in this term base"},
                status=status.HTTP_404_NOT_FOUND,
            )
        
        total_entries = len(term_base.dataframe_backup)
        
        # Validate all indices
        invalid_indices = [i for i in indices if not isinstance(i, int) or i < 0 or i >= total_entries]
        if invalid_indices:
            return Response(
                {
                    "error": f"Invalid indices: {invalid_indices}. Valid range: 0-{total_entries - 1}",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        # Sort indices in descending order to avoid shift issues
        sorted_indices = sorted(set(indices), reverse=True)
        
        deleted_items = []
        for idx in sorted_indices:
            deleted_item = term_base.dataframe_backup.pop(idx)
            deleted_items.append({"index": idx, "item": deleted_item})
        
        term_base.save(update_fields=["dataframe_backup", "updated_at"])
        
        return Response(
            {
                "message": f"Successfully deleted {len(deleted_items)} entries",
                "deleted_count": len(deleted_items),
                "deleted_items": deleted_items,
                "remaining_entries": len(term_base.dataframe_backup),
            }
        )

    @swagger_auto_schema(
        operation_summary="Add term base entry",
        operation_description="Add a new source/target term pair to the term base",
        manual_parameters=[
            openapi.Parameter(
                "term_base_id",
                openapi.IN_PATH,
                description="Term Base ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
        ],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "source_term": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Source term",
                ),
                "target_term": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Target term",
                ),
            },
            required=["source_term", "target_term"],
        ),
        responses={
            201: openapi.Response(description="Entry added successfully"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Term base not found"),
        },
        tags=["term-base"],
    )
    def post(self, request, term_base_id: int):
        """Add new entry to term base (both dataframe_backup and TermBaseEntry)"""
        term_base = get_object_or_404(TermBaseConfig, id=term_base_id)
        
        source_term = request.data.get("source_term")
        target_term = request.data.get("target_term")
        
        if not source_term or not target_term:
            return Response(
                {"error": "source_term and target_term are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        # Add to dataframe_backup (for display API)
        if term_base.dataframe_backup is None:
            term_base.dataframe_backup = []
        
        # Append the new entry
        term_base.dataframe_backup.append({source_term: target_term})
        term_base.save(update_fields=["dataframe_backup", "updated_at"])
        
        # Also create TermBaseEntry record for database storage
        serializer = TermBaseEntryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        term_base_entry = serializer.save(
            term_base=term_base,
            source_language=term_base.source_language,
            target_language=term_base.target_language,
        )
        
        # Return combined response
        new_index = len(term_base.dataframe_backup) - 1
        return Response(
            {
                "message": "Entry added successfully",
                "index": new_index,
                "source": source_term,
                "target": target_term,
                "entry": TermBaseEntrySerializer(term_base_entry).data,
                "total_entries": len(term_base.dataframe_backup),
            },
            status=status.HTTP_201_CREATED,
        )


# === From TermBaseListingAPIView.py ===

import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from apps.term_base.models import TermBaseConfig
from apps.term_base.serializers import TermBaseSerializer
from apps.common.decorators.response import handle_exceptions, log_api_call
from rest_framework.permissions import IsAuthenticated
from apps.common.pagination.standard import StandardPagination
from apps.common.utils.response import ResponseBuilder
from apps.clients.models import ClientProfile
from apps.languages.models import Language
from apps.term_base.services.term_base_manager import TermBaseManager
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

logger = logging.getLogger(__name__)


class TermBaseListingAPIView(APIView):
    """
    API endpoint to list term bases with pagination and filtering
    """

    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = TermBaseManager()

    @swagger_auto_schema(
        operation_description="Get available term bases for a client and language pair",
        operation_summary="List term bases",
        manual_parameters=[
            openapi.Parameter(
                "client_id",
                openapi.IN_QUERY,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_QUERY,
                description="Source language ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_QUERY,
                description="Target language ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "include_data",
                openapi.IN_QUERY,
                description="Include full term base data",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                "Success",
                examples={
                    "application/json": {
                        "success": True,
                        "client_id": 1,
                        "source_language_id": 1,
                        "target_language_id": 2,
                        "available_term_bases": [
                            {
                                "id": 1,
                                "name": "Term Base v1",
                                "version": "v1",
                                "entry_count": 150,
                                "created_at": "2024-01-15T10:30:00Z",
                                "created_by": "user@example.com",
                                "is_saved": True,
                                "file_name": "glossary.xlsx",
                                "file_path": "/uploads/term_bases/glossary.xlsx",
                                "src_header": "Source Term",
                                "trg_header": "Target Term",
                                "is_processed": True,
                                "processing_error": None,
                            }
                        ],
                        "count": 1,
                    }
                },
            ),
            400: "Bad Request",
            500: "Internal Server Error",
        },
    )
    def get(self, request):
        """
        Get available term bases for a client and language pair.

        Query parameters:
        - client_id: Client ID
        - source_language_id: Source language ID
        - target_language_id: Target language ID
        - include_data: If 'true', include full term base data for frontend display
        """
        try:
            client_id = request.query_params.get("client_id")
            source_language_id = request.query_params.get("source_language_id")
            target_language_id = request.query_params.get("target_language_id")
            include_data = (
                request.query_params.get("include_data", "false").lower() == "true"
            )

            if not client_id or not source_language_id or not target_language_id:
                return Response(
                    {
                        "error": "client_id, source_language_id, and target_language_id are required query parameters"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Validate client and languages exist
            try:
                from apps.clients.models import Client, ClientProfile

                client = Client.objects.filter(id=client_id, is_deleted=False).first()
                if not client:
                    client_profile = ClientProfile.objects.filter(
                        id=client_id, is_deleted=False
                    ).select_related("client").first()
                    if not client_profile:
                        raise ClientProfile.DoesNotExist()
                    client = client_profile.client

                source_language = Language.objects.get(id=source_language_id)
                target_language = Language.objects.get(id=target_language_id)
            except (Client.DoesNotExist, ClientProfile.DoesNotExist, Language.DoesNotExist):
                return Response(
                    {
                        "error": "Invalid client_id, source_language_id, or target_language_id provided"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get only saved term bases for listing
            available_term_bases = self.manager.get_saved_term_bases_for_listing(
                client_id=client.id,
                source_language_id=source_language.id,
                target_language_id=target_language.id,
            )

            # Defensive is_default override: even though the query above
            # strictly filters by language pair, mirror the style-guide
            # endpoint's safety net — force is_default=False on any item
            # whose stored language doesn't match the requested pair.
            # Today this is effectively a no-op (the filter guarantees
            # match), but it documents intent and stays correct if the
            # manager-level filter is ever loosened.
            requested_tid = int(target_language.id)
            requested_sid = int(source_language.id)
            for item in available_term_bases:
                if (
                    item.get("target_language_id") != requested_tid
                    or item.get("source_language_id") != requested_sid
                ):
                    item["is_default"] = False

            response_data = {
                "success": True,
                "client_id": client_id,
                "source_language_id": source_language_id,
                "target_language_id": target_language_id,
                "available_term_bases": available_term_bases,
                "count": len(available_term_bases),
            }

            # Include full data if requested
            if include_data and available_term_bases:
                # Get the latest term base data for frontend
                frontend_data = self.manager.get_term_base_data_for_frontend(
                    client_id=client.id,
                    source_language_id=source_language.id,
                    target_language_id=target_language.id,
                    use_latest=True,
                )
                if frontend_data:
                    response_data["term_base_data"] = frontend_data

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error getting available term bases: {str(e)}")
            return Response(
                {"error": f"Failed to get available term bases: {str(e)}"},
                status=status.HTTP_404_NOT_FOUND,
            )


# === From TermBaseManagerAPIView.py ===

"""
Term Base Manager API Views
Handles term base storage, retrieval, and versioning via REST API
"""

import logging
import os
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.decorators import action
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
import pandas as pd
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.shortcuts import get_object_or_404
from django.db import transaction
from pathlib import Path

from apps.term_base.services.term_base_manager import TermBaseManager
from apps.term_base.models import TermBaseConfig
from apps.term_base.serializers import TermBaseConfigListSerializer
from apps.jobs.models import Job
from apps.languages.models import Language
from apps.clients.models import Client, ClientProfile
from apps.common.utils.response import ResponseBuilder

logger = logging.getLogger(__name__)


class TermBaseAPIView(APIView):
    """
    API view for term base operations - listing, uploading, and file management.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = TermBaseManager()

    def _validate_required_fields(self, request, fields):
        """Validate required fields in request"""
        missing_fields = [field for field in fields if field not in request.data]
        if missing_fields:
            return Response(
                {"error": f'Missing required fields: {", ".join(missing_fields)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return None

    def _validate_file_upload(self, request):
        """Validate file upload"""
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            return Response(
                {"error": "No file uploaded"}, status=status.HTTP_400_BAD_REQUEST
            )

        file_ext = uploaded_file.name.lower().split(".")[-1]
        supported_extensions = ["xlsx", "xls", "csv", "tsv"]
        if file_ext not in supported_extensions:
            return Response(
                {
                    "error": f'Unsupported file type: .{file_ext}. Supported: {", ".join(supported_extensions)}'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return uploaded_file

    def _get_client_profile(self, client_id, user):
        """
        Resolve client_id to a ClientProfile, matching the resolution order
        used by TermBaseListingAPIView.get() so upload and list agree.

        Previous behaviour tried ClientProfile.id first, which silently
        diverged from the list endpoint: on setups where both a Client row
        and a ClientProfile row share the same numeric id but point to
        different Clients, uploaded term bases were saved under one
        client_id while the list filtered by another, hiding them.
        """
        # Prefer Client lookup (matches TermBaseListingAPIView resolution order).
        try:
            client = Client.objects.get(id=client_id, is_deleted=False)
            client_profile, _ = ClientProfile.objects.get_or_create(
                user=user, client=client, defaults={"is_primary": True}
            )
            return client_profile
        except Client.DoesNotExist:
            # Fall back to ClientProfile.id only when no matching Client exists.
            try:
                return ClientProfile.objects.get(id=client_id)
            except ClientProfile.DoesNotExist:
                raise ValueError(f"Client with ID {client_id} does not exist")

    def _get_languages(self, source_language_id, target_language_id):
        """Get source and target languages"""
        try:
            source_language = Language.objects.get(id=source_language_id)
            target_language = Language.objects.get(id=target_language_id)
            return source_language, target_language
        except Language.DoesNotExist as e:
            raise ValueError(f"Language not found: {str(e)}")

    def _read_file_data(self, file_path):
        """Read file and return DataFrame with available columns"""
        file_ext = Path(file_path).suffix.lower()

        if file_ext in [".xlsx", ".xls"]:
            df = pd.read_excel(file_path)
        elif file_ext == ".csv":
            df = pd.read_csv(file_path)
        elif file_ext == ".tsv":
            df = pd.read_csv(file_path, sep="\t")
        else:
            raise ValueError(f"Unsupported file type: {file_ext}")

        # Deduplicate columns: pandas auto-suffixes duplicates as "col.1", "col.2", etc.
        # Only keep the first occurrence of each base column name.
        seen = set()
        unique_columns = []
        for col in df.columns:
            # Strip pandas duplicate suffix (e.g., "en_GB.1" -> "en_GB")
            base_name = col.rsplit(".", 1)[0] if "." in col and col.rsplit(".", 1)[1].isdigit() else col
            if base_name not in seen:
                seen.add(base_name)
                unique_columns.append(base_name)
        return unique_columns

    def _handle_file_upload(self, request):
        """Step 1: Handle file upload and return available columns"""
        # Validate required fields
        validation_error = self._validate_required_fields(
            request, ["client_id", "source_language_id", "target_language_id"]
        )
        if validation_error:
            return validation_error

        # Validate file
        uploaded_file = self._validate_file_upload(request)
        if isinstance(uploaded_file, Response):
            return uploaded_file

        # Get parameters
        client_id = request.data.get("client_id")
        source_language_id = request.data.get("source_language_id")
        target_language_id = request.data.get("target_language_id")
        custom_name = request.data.get("custom_name")

        try:
            # Get client profile and languages
            client_profile = self._get_client_profile(client_id, request.user)
            source_language, target_language = self._get_languages(
                source_language_id, target_language_id
            )

            # Get the actual Client instance from ClientProfile
            client = client_profile.client

            # Generate term base name
            term_base_name = self.manager._generate_version_name(
                source_language, target_language, client.id, custom_name
            )

            # Create database record
            with transaction.atomic():
                term_base_config = TermBaseConfig.objects.create(
                    created_by=request.user,
                    client=client,  # Use Client instance, not ClientProfile
                    name=term_base_name,
                    source_language=source_language,
                    target_language=target_language,
                    dataframe_backup={},
                    file_name=uploaded_file.name,
                    is_saved=False,
                )

            # Save uploaded file
            file_extension = Path(uploaded_file.name).suffix
            file_path = default_storage.save(
                f"term_bases/{term_base_name}{file_extension}",
                ContentFile(uploaded_file.read()),
            )
            full_file_path = default_storage.path(file_path)

            # Update database record with file path
            term_base_config.file_path = full_file_path
            term_base_config.save()

            # Read file to get available columns
            available_columns = self._read_file_data(full_file_path)

            return Response(
                {
                    "success": True,
                    "message": "File uploaded successfully. Please select source and target columns.",
                    "term_base_id": term_base_config.id,
                    "name": term_base_name,
                    "extracted_headers": available_columns,
                    "file_name": uploaded_file.name,
                    "file_path": full_file_path,
                    "is_saved": term_base_config.is_saved,
                    "next_step": "column_selection",
                },
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            # Clean up on validation error
            if "term_base_config" in locals():
                term_base_config.delete()
            if "full_file_path" in locals() and os.path.exists(full_file_path):
                os.remove(full_file_path)
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            # Clean up on any other error
            if "term_base_config" in locals():
                term_base_config.delete()
            if "full_file_path" in locals() and os.path.exists(full_file_path):
                os.remove(full_file_path)
            logger.error(f"Error in file upload step: {str(e)}")
            return Response(
                {"error": f"Failed to upload file: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _handle_column_selection(self, request):
        """Step 2: Handle column selection and start processing"""
        # Validate required fields
        validation_error = self._validate_required_fields(
            request, ["term_base_id", "src_header", "trg_header"]
        )
        if validation_error:
            return validation_error

        term_base_id = request.data.get("term_base_id")
        src_header = request.data.get("src_header")
        trg_header = request.data.get("trg_header")

        try:
            # Get term base config
            term_base_config = TermBaseConfig.objects.get(id=term_base_id)

            # Validate file exists
            if not term_base_config.file_path or not os.path.exists(
                term_base_config.file_path
            ):
                return Response(
                    {"error": "File not found. Please upload the file again."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Read file to get available columns
            available_columns = self._read_file_data(term_base_config.file_path)

            # Validate selected columns exist
            if src_header not in available_columns:
                return Response(
                    {
                        "error": f'Source column "{src_header}" not found in file. Available columns: {available_columns}'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if trg_header not in available_columns:
                return Response(
                    {
                        "error": f'Target column "{trg_header}" not found in file. Available columns: {available_columns}'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Update term base with column headers
            term_base_config.src_header = src_header
            term_base_config.trg_header = trg_header
            term_base_config.save()

            # Start background processing task
            from apps.term_base.tasks import process_term_base_file_task

            task = process_term_base_file_task.delay(
                term_base_config.id, term_base_config.file_path
            )

            return Response(
                {
                    "success": True,
                    "message": "Term base processing initiated. Processing in background.",
                    "term_base_id": term_base_config.id,
                    "name": term_base_config.name,
                    "task_id": task.id,
                    "pending_term_base_upload_id": task.id,
                    "status": "processing",
                    "file_path": term_base_config.file_path,
                    "is_saved": term_base_config.is_saved,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        except TermBaseConfig.DoesNotExist:
            return Response(
                {"error": f"Term base with ID {term_base_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error in column selection step: {str(e)}")
            return Response(
                {"error": f"Failed to process column selection: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @swagger_auto_schema(
        operation_description="Two-step term base upload process. Step 1: Upload file and get headers. Step 2: Select columns and process file. The file is stored permanently and dataframe_backup is kept minimal until processing.",
        operation_summary="Upload term base file",
        manual_parameters=[
            openapi.Parameter(
                "file",
                openapi.IN_FORM,
                description="Term base file (Excel/CSV/TSV)",
                type=openapi.TYPE_FILE,
                required=True,
            ),
            openapi.Parameter(
                "client_id",
                openapi.IN_FORM,
                description="Client ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_FORM,
                description="Source language ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_FORM,
                description="Target language ID",
                type=openapi.TYPE_INTEGER,
                required=True,
            ),
            openapi.Parameter(
                "custom_name",
                openapi.IN_FORM,
                description="Optional custom name",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={
            200: "File uploaded successfully - headers returned",
            202: "Processing initiated",
            400: "Bad Request",
            500: "Internal Server Error",
        },
    )
    def post(self, request):
        """
        Two-step term base upload process:

        Step 1 (Column Selection):
        - file: Uploaded term base file (Excel/CSV)
        - client_id: Client ID
        - source_language_id: Source language ID
        - target_language_id: Target language ID
        - custom_name: Optional custom name

        Response: Available columns for selection

        Step 2 (Processing):
        - term_base_id: ID from step 1
        - src_header: Source column header name (e.g., "Source Term", "English")
        - trg_header: Target column header name (e.g., "Target Term", "French")

        Response: Processing initiated with task ID
        """
        try:
            # Check if this is step 1 (file upload) or step 2 (column selection)
            has_file = "file" in request.FILES
            has_columns = "src_header" in request.data and "trg_header" in request.data

            if has_file and not has_columns:
                # Step 1: File upload - return available columns
                return self._handle_file_upload(request)
            elif has_columns and "term_base_id" in request.data:
                # Step 2: Column selection - process the file
                return self._handle_column_selection(request)
            else:
                return Response(
                    {
                        "error": "Invalid request. For step 1, provide file, client_id, source_language_id, target_language_id. For step 2, provide term_base_id, src_header, trg_header."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except Exception as e:
            logger.error(f"Error initiating term base upload: {str(e)}")
            return Response(
                {"error": f"Failed to initiate term base upload: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class JobTermBaseAPIView(APIView):
    """
    API view for job-specific term base configuration.
    """

    permission_classes = [IsAuthenticated]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = TermBaseManager()

    def get(self, request, job_id):
        """
        Get term base configuration for a specific job.

        Parameters:
        - job_id: Job ID
        """
        try:
            job = get_object_or_404(Job, id=job_id)

            # Check if job has term base configuration
            if not hasattr(job, "term_base_config") or not job.term_base_config:
                return Response(
                    {
                        "success": True,
                        "job_id": job_id,
                        "term_base_config": {
                            "has_term_base": False,
                            "is_active": False,
                            "message": "No term base configured for this job",
                        },
                    }
                )

            term_base_config = job.term_base_config

            config_data = {
                "term_base_id": (
                    term_base_config.term_base.id
                    if term_base_config.term_base
                    else None
                ),
                "term_base_name": (
                    term_base_config.term_base.name
                    if term_base_config.term_base
                    else None
                ),
                "source_language": term_base_config.source_language.code,
                "target_language": term_base_config.target_language.code,
                "is_active": term_base_config.is_active,
                "has_term_base": term_base_config.has_term_base,
            }

            return Response(
                {"success": True, "job_id": job_id, "term_base_config": config_data}
            )

        except Exception as e:
            logger.error(f"Error getting job term base config: {str(e)}")
            return Response(
                {"error": f"Failed to get job term base configuration: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def post(self, request, job_id):
        """
        Configure term base for a specific job.

        Parameters:
        - job_id: Job ID

        Request data:
        - term_base_id: Term base ID (optional - can be None to skip)
        - is_active: Whether term base processing is active
        """
        try:
            job = get_object_or_404(Job, id=job_id)

            # Validate term base ID if provided
            term_base_id = request.data.get("term_base_id")
            if term_base_id:
                try:
                    from apps.term_base.models import TermBaseConfig

                    term_base = TermBaseConfig.objects.get(id=term_base_id)
                except TermBaseConfig.DoesNotExist:
                    return Response(
                        {"error": f"Term base with ID {term_base_id} not found"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Create or update job term base configuration
            from apps.term_base.models import JobTermBase

            job_term_base, created = JobTermBase.objects.get_or_create(
                job=job,
                defaults={
                    "term_base_id": term_base_id,
                    "source_language": job.source_language,
                    "target_language": job.target_language,
                    "is_active": request.data.get("is_active", True),
                },
            )

            if not created:
                # Update existing configuration
                job_term_base.term_base_id = term_base_id
                job_term_base.is_active = request.data.get("is_active", True)
                job_term_base.save()

            return Response(
                {
                    "success": True,
                    "message": "Term base configuration updated successfully",
                    "job_id": job_id,
                    "term_base_id": term_base_id,
                    "created": created,
                },
                status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
            )

        except Exception as e:
            logger.error(f"Error configuring job term base: {str(e)}")
            return Response(
                {"error": f"Failed to configure job term base: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class TermBaseSettingsAPIView(APIView):
    """
    API view for updating term base settings and configuration
    """

    permission_classes = [IsAuthenticated]

    def _validate_term_base(self, term_base_id):
        """Validate and get term base config"""
        if not term_base_id:
            raise ValueError("term_base_id is required")

        try:
            return TermBaseConfig.objects.get(id=term_base_id)
        except TermBaseConfig.DoesNotExist:
            raise ValueError(f"Term base with ID {term_base_id} not found")

    def _validate_file_exists(self, file_path):
        """Validate file exists"""
        if not file_path or not os.path.exists(file_path):
            raise ValueError("File not found. Please upload the file again.")

    def _validate_columns_exist(self, df, src_header, trg_header):
        """Validate selected columns exist in DataFrame"""
        available_columns = df.columns.tolist()

        if src_header not in available_columns:
            raise ValueError(
                f'Source column "{src_header}" not found in file. Available columns: {available_columns}'
            )

        if trg_header not in available_columns:
            raise ValueError(
                f'Target column "{trg_header}" not found in file. Available columns: {available_columns}'
            )

    def _process_term_data(self, df, src_header, trg_header):
        """Process term data from DataFrame"""
        source_terms = []
        target_terms = []

        if src_header in df.columns and trg_header in df.columns:
            for _, row in df.iterrows():
                source_term = str(row[src_header]).strip()
                target_term = str(row[trg_header]).strip()

                if (
                    source_term
                    and target_term
                    and source_term != "nan"
                    and target_term != "nan"
                ):
                    source_terms.append(source_term)
                    target_terms.append(target_term)

        # Store as array of objects: [{source_term: target_term}, ...]
        term_pairs = []
        for i in range(len(source_terms)):
            term_pairs.append({source_terms[i]: target_terms[i]})

        return term_pairs

    @swagger_auto_schema(
        operation_description="Update term base settings including headers, name, and business logic flags. If source and target columns are provided, the file will be processed and term data will be stored in the database.",
        operation_summary="Update term base settings and process file",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "term_base_id": openapi.Schema(
                    type=openapi.TYPE_INTEGER, description="Term base ID"
                ),
                "name": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Optional custom name for the term base (if provided, will update the existing name)",
                ),
                "src_header": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Source column header name (if provided, file will be processed)",
                ),
                "trg_header": openapi.Schema(
                    type=openapi.TYPE_STRING,
                    description="Target column header name (if provided, file will be processed)",
                ),
                "is_saved": openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    description="Business logic flag for term base processing",
                ),
            },
            required=["term_base_id"],
        ),
        responses={
            200: openapi.Response(
                description="Term base settings updated successfully",
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        "success": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "message": openapi.Schema(type=openapi.TYPE_STRING),
                        "term_base_id": openapi.Schema(type=openapi.TYPE_INTEGER),
                        "name": openapi.Schema(type=openapi.TYPE_STRING),
                        "src_header": openapi.Schema(type=openapi.TYPE_STRING),
                        "trg_header": openapi.Schema(type=openapi.TYPE_STRING),
                        "is_saved": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "is_processed": openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        "file_path": openapi.Schema(type=openapi.TYPE_STRING),
                        "file_name": openapi.Schema(type=openapi.TYPE_STRING),
                        "term_pairs_count": openapi.Schema(type=openapi.TYPE_INTEGER),
                    },
                ),
            ),
            400: openapi.Response(
                description="Bad Request - Invalid parameters or file processing error"
            ),
            404: openapi.Response(description="Not Found - Term base not found"),
            500: openapi.Response(description="Internal Server Error"),
        },
    )
    def put(self, request):
        """
        Update term base settings including column headers, name, and business logic flags.
        If source and target columns are provided, process the file and store term data.

        Request data:
        - term_base_id: Term base ID (required)
        - name: Optional custom name for the term base (if provided, will update the existing name)
        - src_header: Source column header name (optional)
        - trg_header: Target column header name (optional)
        - is_saved: Business logic flag (optional)
        """
        try:
            term_base_id = request.data.get("term_base_id")

            # Validate term base
            term_base_config = self._validate_term_base(term_base_id)

            # Update fields if provided
            updated_fields = []

            if "name" in request.data:
                term_base_config.name = request.data["name"]
                updated_fields.append("name")

            if "src_header" in request.data:
                term_base_config.src_header = request.data["src_header"]
                updated_fields.append("src_header")

            if "trg_header" in request.data:
                term_base_config.trg_header = request.data["trg_header"]
                updated_fields.append("trg_header")

            if "is_saved" in request.data:
                term_base_config.is_saved = bool(request.data["is_saved"])
                updated_fields.append("is_saved")

            # Persist any scalar field changes first.
            if updated_fields:
                term_base_config.save()

            # Process file if both headers are provided. rebuild_dataframe_backup
            # saves dataframe_backup + is_processed internally.
            processed = False
            if ("src_header" in request.data and "trg_header" in request.data) or (
                term_base_config.src_header and term_base_config.trg_header
            ):
                count = term_base_config.rebuild_dataframe_backup()
                processed = True
                updated_fields.extend(["dataframe_backup", "is_processed"])
                logger.info(
                    f"Term base processing completed. ID: {term_base_id}, Term pairs stored: {count}"
                )

            if not updated_fields and not processed:
                return Response(
                    {"error": "No fields provided for update"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response(
                {
                    "success": True,
                    "message": f'Term base settings updated successfully. Updated fields: {", ".join(updated_fields)}',
                    "term_base_id": term_base_config.id,
                    "name": term_base_config.name,
                    "src_header": term_base_config.src_header,
                    "trg_header": term_base_config.trg_header,
                    "is_saved": term_base_config.is_saved,
                    "is_processed": term_base_config.is_processed,
                    "file_path": term_base_config.file_path,
                    "file_name": term_base_config.file_name,
                    "term_pairs_count": (
                        len(term_base_config.dataframe_backup)
                        if isinstance(term_base_config.dataframe_backup, list)
                        else 0
                    ),
                },
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error updating term base settings: {str(e)}")
            return Response(
                {"error": f"Failed to update term base settings: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# === From TermBaseUploadAPIView.py ===

# views/TermBaseUploadAPIView.py

import logging
import pandas as pd
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from django.shortcuts import get_object_or_404
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.db import transaction
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from pathlib import Path

from apps.term_base.models import TermBaseConfig
from apps.clients.models import Client, ClientProfile
from apps.languages.models import Language
from apps.term_base.services.term_base_manager import TermBaseManager
from apps.common.utils.response import ResponseBuilder

logger = logging.getLogger(__name__)


class TermBaseUploadAPIView(APIView):
    """
    Client-centric API view for uploading term base files.
    All uploads are scoped to a specific client via URL parameter.
    
    URL pattern: /api/term-base/client/<client_id>/upload/
    
    Two-step process:
    1. Upload file → Get term_base_id with available columns
    2. Update term base → Set source_language_id, target_language_id, name, and column headers
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.manager = TermBaseManager()

    @swagger_auto_schema(
        operation_summary="Upload Term Base File",
        operation_description="""
        Upload a term base file for a specific client.
        This is the first step in a two-step process:
        1. Upload file → Get term_base_id with available columns
        2. Update term base → Set source_language_id, target_language_id, name, and column headers
        
        **Supported File Types:**
        - XLSX, XLS (Excel files)
        - CSV (Comma-separated values)
        - TSV (Tab-separated values)
        
        **File Limits:**
        - Maximum 10MB per file
        
        **Process:**
        1. File is uploaded and stored
        2. File is read to extract available column headers
        3. Term base record is created with temporary name
        4. Frontend can display columns for user to select
        5. User selects source/target columns, languages, and name
        6. Update term base with selections using PATCH endpoint
        
        **Request:**
        - `file`: File to upload (required)
        - `source_language_id`: Source language ID (optional - can be set later)
        - `target_language_id`: Target language ID (optional - can be set later)
        - `name`: Optional custom name (can be set later)
        """,
        manual_parameters=[
            openapi.Parameter(
                "file",
                openapi.IN_FORM,
                description="Term base file to upload (XLSX, XLS, CSV, TSV)",
                type=openapi.TYPE_FILE,
                required=True,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_FORM,
                description="Source language ID (optional - can be set later via update)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_FORM,
                description="Target language ID (optional - can be set later via update)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "name",
                openapi.IN_FORM,
                description="Optional custom name (can be set later via update)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={
            201: openapi.Response(
                description="File uploaded and columns extracted successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "Term base file uploaded successfully. Update with languages, name, and column headers using PATCH endpoint.",
                        "data": {
                            "term_base_id": 1,
                            "name": "Term Base - terms.xlsx (Pending)",
                            "file_name": "terms.xlsx",
                            "file_path": "term_bases/terms.xlsx",
                            "available_columns": ["Source", "Target", "Context", "Notes"],
                            "source_language_id": None,
                            "target_language_id": None,
                            "needs_update": True,
                            "update_endpoint": "/api/term-base/client/1/term-bases/1/"
                        }
                    }
                }
            ),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Client or language not found"),
        },
    )
    def post(self, request, client_id):
        """
        Upload term base file for a specific client.
        
        Path Parameters:
        - client_id: Client ID (from URL)
        
        Form Data:
        - file: Term base file (required)
        - source_language_id: Source language ID (optional)
        - target_language_id: Target language ID (optional)
        - name: Optional custom name
        """
        try:
            # Verify client exists - handle both Client ID and ClientProfile ID
            # First try to get Client directly
            client = Client.objects.filter(id=client_id, is_deleted=False).first()
            if not client:
                # If not found, try to get ClientProfile and use its client
                try:
                    client_profile = ClientProfile.objects.filter(
                        id=client_id, is_deleted=False
                    ).select_related("client").first()
                    if not client_profile:
                        return ResponseBuilder.error(
                            message="Client not found",
                            status_code=status.HTTP_404_NOT_FOUND,
                        ).to_response()
                    client = client_profile.client
                except ClientProfile.DoesNotExist:
                    return ResponseBuilder.error(
                        message="Client not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    ).to_response()
            
            if not client:
                return ResponseBuilder.error(
                    message="Client not found",
                    status_code=status.HTTP_404_NOT_FOUND,
                ).to_response()
            
            # Validate file
            uploaded_file = request.FILES.get("file")
            if not uploaded_file:
                return ResponseBuilder.validation_error(
                    message="No file uploaded",
                    error_details={"file": ["File is required"]}
                ).to_response()
            
            # Validate file extension
            file_ext = Path(uploaded_file.name).suffix.lower()
            supported_extensions = [".xlsx", ".xls", ".csv", ".tsv"]
            if file_ext not in supported_extensions:
                return ResponseBuilder.validation_error(
                    message="Unsupported file type",
                    error_details={
                        "file": [
                            f"Unsupported file type: {file_ext}. "
                            f"Supported: {', '.join(supported_extensions)}"
                        ]
                    }
                ).to_response()
            
            # Get optional fields
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            custom_name = request.data.get("name")
            
            # Validate languages if provided
            source_language = None
            target_language = None
            if source_language_id or target_language_id:
                if not source_language_id or not target_language_id:
                    return ResponseBuilder.validation_error(
                        message="Both source_language_id and target_language_id must be provided together",
                        error_details={
                            "languages": ["Both source and target language IDs are required if one is provided"]
                        }
                    ).to_response()
                
                try:
                    source_language = Language.objects.get(id=source_language_id)
                    target_language = Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return ResponseBuilder.validation_error(
                        message="Invalid language ID",
                        error_details={"language": [f"Language not found: {str(e)}"]}
                    ).to_response()
            
            # Save file
            file_path = default_storage.save(
                f"term_bases/{uploaded_file.name}",
                ContentFile(uploaded_file.read())
            )
            full_file_path = default_storage.path(file_path)
            
            # Read file to get available columns
            try:
                if file_ext in [".xlsx", ".xls"]:
                    df = pd.read_excel(full_file_path, nrows=0)  # Read only headers
                elif file_ext == ".csv":
                    df = pd.read_csv(full_file_path, nrows=0)
                elif file_ext == ".tsv":
                    df = pd.read_csv(full_file_path, sep="\t", nrows=0)
                
                available_columns = df.columns.tolist()
            except Exception as e:
                # Clean up file if reading fails
                default_storage.delete(file_path)
                return ResponseBuilder.error(
                    message=f"Failed to read file: {str(e)}",
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            # Generate temporary name if languages provided, otherwise use default
            if source_language and target_language:
                term_base_name = self.manager._generate_version_name(
                    source_language, target_language, client.id, custom_name
                )
            else:
                # Use temporary name - will be updated later
                term_base_name = custom_name or f"Term Base - {uploaded_file.name} (Pending)"
            
            # Create term base record
            with transaction.atomic():
                term_base_config = TermBaseConfig.objects.create(
                    created_by=request.user,
                    client=client,
                    name=term_base_name,
                    source_language=source_language,
                    target_language=target_language,
                    file_name=uploaded_file.name,
                    file_path=full_file_path,
                    dataframe_backup=None,  # Will be set when processing
                    is_processed=False,
                )
            
            return ResponseBuilder.created(
                data={
                    "term_base_id": term_base_config.id,
                    "name": term_base_name,
                    "file_name": uploaded_file.name,
                    "file_path": file_path,
                    "available_columns": available_columns,
                    "source_language_id": source_language_id,
                    "target_language_id": target_language_id,
                    "needs_update": not (source_language_id and target_language_id),
                    "update_endpoint": f"/api/term-base/client/{client.id}/term-bases/{term_base_config.id}/",
                },
                message="Term base file uploaded successfully. Update with languages, name, and column headers using PATCH endpoint.",
            ).to_response()
            
        except Exception as e:
            logger.error(
                f"Error uploading term base file for client {client_id}: {str(e)}",
                exc_info=True
            )
            return ResponseBuilder.error(
                message="Failed to upload term base file",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()



# === From TermBaseViewSet.py ===

# views/TermBaseViewSet.py

import logging
import pandas as pd
from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.shortcuts import get_object_or_404
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.db import transaction
from pathlib import Path
from drf_yasg.utils import no_body, swagger_auto_schema
from drf_yasg import openapi

from apps.term_base.models import TermBaseConfig
from apps.clients.models import Client
from apps.languages.models import Language
from apps.term_base.serializers import (
    TermBaseConfigListSerializer,
    TermBaseConfigDetailSerializer,
    TermBaseConfigCreateUpdateSerializer,
)
from apps.term_base.services.term_base_manager import TermBaseManager
from apps.common.utils.response import ResponseBuilder
from apps.common.pagination.standard import StandardPagination

logger = logging.getLogger(__name__)


class TermBaseViewSet(viewsets.ModelViewSet):
    """
    ViewSet for CRUD operations on Term Bases.
    All operations are client-centric - term bases are scoped to a specific client.
    
    URL pattern: /api/term-base/client/<client_id>/term-bases/
    """

    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination
    parser_classes = [MultiPartParser, FormParser, JSONParser]  # Support both JSON and file uploads

    def get_queryset(self):
        """Filter term bases by client_id from URL"""
        client_id = self.kwargs.get("client_id")
        queryset = TermBaseConfig.objects.filter(client_id=client_id).select_related(
            "client",
            "source_language",
            "target_language",
            "created_by",
        ).prefetch_related("entries")
        
        # Apply search filter if provided
        search = self.request.query_params.get("search", None)
        if search:
            queryset = queryset.filter(name__icontains=search)
        
        return queryset.order_by("-created_at")

    def get_serializer_class(self):
        """Return appropriate serializer based on action"""
        if self.action == "retrieve":
            return TermBaseConfigDetailSerializer
        elif self.action in ["create", "update", "partial_update"]:
            return TermBaseConfigCreateUpdateSerializer
        return TermBaseConfigListSerializer

    def get_serializer_context(self):
        """Add client to serializer context"""
        context = super().get_serializer_context()
        if getattr(self, "swagger_fake_view", False):
            return context
        client_id = self.kwargs.get("client_id")
        client = get_object_or_404(Client, id=client_id, is_deleted=False)
        context["client"] = client
        return context

    @swagger_auto_schema(
        operation_summary="List Term Bases for a Client",
        operation_description="""
        Get a paginated list of all term bases for a specific client.
        
        **Query Parameters:**
        - `search`: Search term bases by name (case-insensitive)
        - `page`: Page number for pagination
        - `page_size`: Number of results per page (max: 100)
        """,
        manual_parameters=[
            openapi.Parameter(
                "search",
                openapi.IN_QUERY,
                description="Search term bases by name",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Results per page (max: 100)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(description="Term bases retrieved successfully"),
            404: openapi.Response(description="Client not found"),
        },
    )
    def list(self, request, client_id=None):
        """List all term bases for a client"""
        try:
            # Verify client exists
            client = get_object_or_404(Client, id=client_id, is_deleted=False)
            
            queryset = self.filter_queryset(self.get_queryset())
            page = self.paginate_queryset(queryset)
            
            if page is not None:
                serializer = self.get_serializer(page, many=True)
                return self.get_paginated_response(serializer.data)
            
            serializer = self.get_serializer(queryset, many=True)
            return ResponseBuilder.success(
                data=serializer.data,
                message="Term bases retrieved successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error listing term bases for client {client_id}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to retrieve term bases",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Retrieve Term Base Details",
        operation_description="Get detailed information about a specific term base",
        responses={
            200: openapi.Response(description="Term base retrieved successfully"),
            404: openapi.Response(description="Term base not found"),
        },
    )
    def retrieve(self, request, client_id=None, pk=None):
        """Retrieve a specific term base"""
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            term_base = get_object_or_404(self.get_queryset(), pk=pk)
            serializer = self.get_serializer(term_base)
            
            return ResponseBuilder.success(
                data=serializer.data,
                message="Term base retrieved successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error retrieving term base {pk}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to retrieve term base",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Create Term Base",
        operation_description="""
        **Note:** Term bases are created by uploading a file first.
        
        To create a term base:
        1. Upload file: `POST /api/term-base/client/<client_id>/upload/`
        2. Update with languages and headers: `PATCH /api/term-base/client/<client_id>/term-bases/<id>/`
        
        This endpoint is disabled. Use the upload endpoint instead.
        """,
        responses={
            405: openapi.Response(description="Method not allowed - Use upload endpoint instead"),
        },
    )
    def create(self, request, client_id=None):
        """Create is disabled - use upload endpoint instead"""
        return ResponseBuilder.error(
            message="Term bases must be created by uploading a file first. Use POST /api/term-base/client/<client_id>/upload/",
            status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
            error_details={
                "upload_endpoint": f"/api/term-base/client/{client_id}/upload/",
                "workflow": [
                    "1. Upload file using POST /api/term-base/client/<client_id>/upload/",
                    "2. Update with languages and headers using PATCH /api/term-base/client/<client_id>/term-bases/<id>/"
                ]
            }
        ).to_response()

    @swagger_auto_schema(
        operation_summary="Update Term Base",
        operation_description="Update an existing term base (full update)",
        request_body=TermBaseConfigCreateUpdateSerializer,
        responses={
            200: openapi.Response(description="Term base updated successfully"),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Term base not found"),
        },
    )
    def update(self, request, client_id=None, pk=None):
        """Update a term base (full update)"""
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            term_base = get_object_or_404(self.get_queryset(), pk=pk)
            serializer = self.get_serializer(term_base, data=request.data)
            serializer.is_valid(raise_exception=True)
            updated_term_base = serializer.save()
            
            # Return updated term base with detail serializer
            detail_serializer = TermBaseConfigDetailSerializer(updated_term_base)
            response_data = detail_serializer.data
            response_data["file_id"] = updated_term_base.id  # Add file_id (term base ID)
            
            return ResponseBuilder.success(
                data=response_data,
                message="Term base updated successfully",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error updating term base {pk}: {str(e)}", exc_info=True)
            if hasattr(e, "detail"):
                return ResponseBuilder.validation_error(
                    message="Validation failed",
                    error_details=e.detail,
                ).to_response()
            return ResponseBuilder.error(
                message="Failed to update term base",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Partially Update Term Base",
        operation_description="""
        Partially update an existing term base.
        
        **Supports two update modes:**
        
        1. **JSON Update (without file):** Update fields like name, languages, headers
           - Content-Type: application/json
           - Fields: name, source_language_id, target_language_id, src_header, trg_header, etc.
        
        2. **File Update (with file):** Replace the term base file
           - Content-Type: multipart/form-data
           - Fields: file (required), name, source_language_id, target_language_id, src_header, trg_header (all optional)
           - When a file is uploaded:
             * New file is saved and replaces the old one
             * Available columns are extracted from the new file
             * is_processed is reset to False
             * dataframe_backup is cleared
             * Other fields (name, languages, headers) can be updated simultaneously
        """,
        request_body=no_body,
        consumes=["multipart/form-data"],
        manual_parameters=[
            openapi.Parameter(
                "file",
                openapi.IN_FORM,
                description="New term base file to replace existing file (optional - only if updating file)",
                type=openapi.TYPE_FILE,
                required=False,
            ),
            openapi.Parameter(
                "name",
                openapi.IN_FORM,
                description="Term base name (optional)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "source_language_id",
                openapi.IN_FORM,
                description="Source language ID (optional)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "target_language_id",
                openapi.IN_FORM,
                description="Target language ID (optional)",
                type=openapi.TYPE_INTEGER,
                required=False,
            ),
            openapi.Parameter(
                "src_header",
                openapi.IN_FORM,
                description="Source column header (optional)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
            openapi.Parameter(
                "trg_header",
                openapi.IN_FORM,
                description="Target column header (optional)",
                type=openapi.TYPE_STRING,
                required=False,
            ),
        ],
        responses={
            200: openapi.Response(
                description="Term base updated successfully",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "Term base updated successfully",
                        "data": {
                            "id": 1,
                            "file_id": 1,
                            "name": "Updated Term Base",
                            "file_name": "new_terms.xlsx",
                            "available_columns": ["Source", "Target", "Context"],
                            "is_processed": False,
                            "file_replaced": True
                        }
                    }
                }
            ),
            400: openapi.Response(description="Validation error"),
            404: openapi.Response(description="Term base not found"),
        },
    )
    def partial_update(self, request, client_id=None, pk=None):
        """
        Partially update a term base.
        Supports both JSON updates and file uploads.
        """
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            term_base = get_object_or_404(self.get_queryset(), pk=pk)
            
            # Check if a file is being uploaded
            uploaded_file = request.FILES.get("file")
            
            if uploaded_file:
                # Handle file upload + field updates
                return self._handle_file_update(request, term_base, uploaded_file, client_id)
            else:
                # Handle regular JSON/form field updates only
                serializer = self.get_serializer(term_base, data=request.data, partial=True)
                serializer.is_valid(raise_exception=True)
                updated_term_base = serializer.save()
                
                # Return updated term base with detail serializer
                detail_serializer = TermBaseConfigDetailSerializer(updated_term_base)
                response_data = detail_serializer.data
                response_data["file_id"] = updated_term_base.id  # Add file_id (term base ID)
                
                return ResponseBuilder.success(
                    data=response_data,
                    message="Term base updated successfully",
                ).to_response()
            
        except Exception as e:
            logger.error(f"Error partially updating term base {pk}: {str(e)}", exc_info=True)
            if hasattr(e, "detail"):
                return ResponseBuilder.validation_error(
                    message="Validation failed",
                    error_details=e.detail,
                ).to_response()
            return ResponseBuilder.error(
                message="Failed to update term base",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()
    
    def _handle_file_update(self, request, term_base, uploaded_file, client_id):
        """
        Handle file replacement during PATCH update.
        Extracts columns from new file and updates term base.
        """
        try:
            # Validate file extension
            file_ext = Path(uploaded_file.name).suffix.lower()
            supported_extensions = [".xlsx", ".xls", ".csv", ".tsv"]
            if file_ext not in supported_extensions:
                return ResponseBuilder.validation_error(
                    message="Unsupported file type",
                    error_details={
                        "file": [
                            f"Unsupported file type: {file_ext}. "
                            f"Supported: {', '.join(supported_extensions)}"
                        ]
                    }
                ).to_response()
            
            # Get optional fields from request
            name = request.data.get("name")
            source_language_id = request.data.get("source_language_id")
            target_language_id = request.data.get("target_language_id")
            src_header = request.data.get("src_header")
            trg_header = request.data.get("trg_header")
            
            # Validate languages if provided
            source_language = None
            target_language = None
            if source_language_id or target_language_id:
                if not source_language_id or not target_language_id:
                    return ResponseBuilder.validation_error(
                        message="Both source_language_id and target_language_id must be provided together",
                        error_details={
                            "languages": ["Both source and target language IDs are required if one is provided"]
                        }
                    ).to_response()
                
                try:
                    source_language = Language.objects.get(id=source_language_id)
                    target_language = Language.objects.get(id=target_language_id)
                except Language.DoesNotExist as e:
                    return ResponseBuilder.validation_error(
                        message="Invalid language ID",
                        error_details={"language": [f"Language not found: {str(e)}"]}
                    ).to_response()
            
            # Delete old file if it exists
            if term_base.file_path:
                try:
                    default_storage.delete(term_base.file_path)
                except Exception as e:
                    logger.warning(f"Failed to delete old file {term_base.file_path}: {str(e)}")
            
            # Save new file
            file_path = default_storage.save(
                f"term_bases/{uploaded_file.name}",
                ContentFile(uploaded_file.read())
            )
            full_file_path = default_storage.path(file_path)
            
            # Read file to get available columns
            try:
                if file_ext in [".xlsx", ".xls"]:
                    df = pd.read_excel(full_file_path, nrows=0)  # Read only headers
                elif file_ext == ".csv":
                    df = pd.read_csv(full_file_path, nrows=0)
                elif file_ext == ".tsv":
                    df = pd.read_csv(full_file_path, sep="\t", nrows=0)
                
                available_columns = df.columns.tolist()
            except Exception as e:
                # Clean up file if reading fails
                default_storage.delete(file_path)
                return ResponseBuilder.error(
                    message=f"Failed to read file: {str(e)}",
                    status_code=status.HTTP_400_BAD_REQUEST,
                ).to_response()
            
            # Update term base with new file and other fields
            with transaction.atomic():
                # Update file-related fields
                term_base.file_name = uploaded_file.name
                term_base.file_path = full_file_path
                
                # Reset processing status since it's a new file
                term_base.is_processed = False
                term_base.dataframe_backup = None
                term_base.processing_error = None
                
                # Update other fields if provided
                if name:
                    term_base.name = name
                if source_language:
                    term_base.source_language = source_language
                if target_language:
                    term_base.target_language = target_language
                if src_header:
                    term_base.src_header = src_header
                if trg_header:
                    term_base.trg_header = trg_header
                
                term_base.save()
            
            # Return updated term base with available columns
            detail_serializer = TermBaseConfigDetailSerializer(term_base)
            response_data = detail_serializer.data
            response_data["available_columns"] = available_columns
            response_data["file_replaced"] = True
            response_data["file_id"] = term_base.id  # Add file_id (term base ID)
            
            return ResponseBuilder.success(
                data=response_data,
                message="Term base file replaced and updated successfully. File columns extracted. Reset is_processed to False.",
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error handling file update for term base {term_base.id}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message=f"Failed to update term base file: {str(e)}",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()

    @swagger_auto_schema(
        operation_summary="Delete Term Base",
        operation_description="Delete a term base",
        responses={
            204: openapi.Response(description="Term base deleted successfully"),
            404: openapi.Response(description="Term base not found"),
        },
    )
    def destroy(self, request, client_id=None, pk=None):
        """Delete a term base"""
        try:
            # Verify client exists
            get_object_or_404(Client, id=client_id, is_deleted=False)
            
            term_base = get_object_or_404(self.get_queryset(), pk=pk)
            term_base.delete()
            
            return ResponseBuilder.success(
                data=None,
                message="Term base deleted successfully",
                status_code=status.HTTP_200_OK,
            ).to_response()
            
        except Exception as e:
            logger.error(f"Error deleting term base {pk}: {str(e)}", exc_info=True)
            return ResponseBuilder.error(
                message="Failed to delete term base",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).to_response()



# === From term_base_matches_api.py ===

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from apps.term_base.models import TermBaseMatch
from apps.jobs.models import Job
from apps.jobs.services.term_base_matching_service import TermBaseMatchingService
from apps.lqa.permissions import LQAAuthenticatedPermission
import logging

logger = logging.getLogger(__name__)


class TermBaseMatchesAPIView(APIView):
    """API view to get term base matches for a specific job with optional segment filtering and pagination"""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        tags=["term-base"],
        operation_description="""
        Get term base matches for a specific job. 
        
        - For a single segment TB matches, pass `segment_id` (alias: `segment_order`).
          The response will contain only that segment's matches without pagination.
        - If no segment is specified, all matches are returned (paginated as before).
        
        **Parameters:**
        - job_id: ID of the job to get term base matches for
        - segment_id: (Recommended) Segment order to fetch matches for a single segment
        - segment_order: (Legacy alias) Same as segment_id
        - page: (Optional, only when no segment is specified) Page number (default: 1)
        - page_size: (Optional, only when no segment is specified) Results per page (default: 10, max: 50)
        
        **Usage:**
        - GET /api/term-base/matches/102/?segment_id=5 (matches for segment 5)
        - GET /api/term-base/matches/102/ (all matches for job 102, paginated)
        - GET /api/term-base/matches/102/?page=2&page_size=5 (paginated results)
        """,
        manual_parameters=[
            openapi.Parameter(
                "job_id",
                openapi.IN_PATH,
                description="ID of the job to get term base matches for",
                type=openapi.TYPE_INTEGER,
                required=True,
                example=102,
            ),
            openapi.Parameter(
                "segment_id",
                openapi.IN_QUERY,
                description="Segment order to fetch matches for a single segment (alias: segment_order)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=5,
            ),
            openapi.Parameter(
                "segment_order",
                openapi.IN_QUERY,
                description="Legacy alias of segment_id (will be deprecated)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=5,
            ),
            openapi.Parameter(
                "page",
                openapi.IN_QUERY,
                description="Page number for pagination (default: 1)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=1,
            ),
            openapi.Parameter(
                "page_size",
                openapi.IN_QUERY,
                description="Results per page (default: 10, max: 50)",
                type=openapi.TYPE_INTEGER,
                required=False,
                example=10,
            ),
        ],
    )
    def get(self, request, job_id):
        """Get term base matches for a specific job with optional segment filtering and pagination"""
        try:
            job_id = int(job_id)
        except (ValueError, TypeError):
            return Response(
                {"error": "Invalid job ID"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Support segment_id (preferred) and segment_order (legacy alias)
        segment_order = request.query_params.get(
            "segment_id"
        ) or request.query_params.get("segment_order")
        if segment_order:
            try:
                segment_order = int(segment_order)
            except (ValueError, TypeError):
                return Response(
                    {"error": "Invalid segment order"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Check if job exists
        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response(
                {"error": "Job not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Query matches directly from DB
        qs = TermBaseMatch.objects.filter(job_id=job_id, is_deleted=False)
        total_in_db = qs.count()

        if segment_order is not None:
            qs = qs.filter(segment_order=segment_order)

        qs = qs.order_by("segment_order", "-match_score")

        # If a specific segment was requested, return that segment's TB matches
        if segment_order is not None:
            tb_matches = [
                {
                    "matched_source": m.matched_source,
                    "matched_target": m.matched_target,
                    "match_score": m.match_score,
                    "match_type": m.match_type,
                }
                for m in qs
            ]
            return Response(
                {
                    "job_id": job_id,
                    "segment_order": segment_order,
                    "count": len(tb_matches),
                    "total_matches_in_db": total_in_db,
                    "tb_matches": tb_matches,
                },
                status=status.HTTP_200_OK,
            )

        # No specific segment → paginated response
        page = int(request.query_params.get("page", 1))
        page_size = min(int(request.query_params.get("page_size", 10)), 50)
        start_index = (page - 1) * page_size
        end_index = start_index + page_size

        results = [
            {
                "id": m.id,
                "job_id": m.job_id,
                "segment_order": m.segment_order,
                "matched_source": m.matched_source,
                "matched_target": m.matched_target,
                "match_score": m.match_score,
                "match_type": m.match_type,
                "created_at": m.created_at.isoformat(),
                "updated_at": m.updated_at.isoformat(),
            }
            for m in qs[start_index:end_index]
        ]

        return Response(
            {
                "count": total_in_db,
                "results": results,
                "job_info": {"id": job.id, "name": job.name, "status": job.status},
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, job_id):
        """
        Trigger term base matching synchronously for a job.

        Runs matching inline (no Celery) and returns the result immediately.
        Useful for diagnosing why a job has no TB matches.

        POST /api/term-base/matches/<job_id>/
        """
        from apps.jobs.tasks import run_term_base_matching

        try:
            job = Job.objects.get(id=job_id, is_deleted=False)
        except Job.DoesNotExist:
            return Response({"error": "Job not found"}, status=status.HTTP_404_NOT_FOUND)

        if not job.term_base_id:
            return Response(
                {"error": "Job has no term base assigned"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = run_term_base_matching(job_id)
        http_status = status.HTTP_200_OK if result.get("success") else status.HTTP_500_INTERNAL_SERVER_ERROR
        return Response(result, status=http_status)


class TermBaseSetDefaultAPIView(APIView):
    """Toggle default status for a term base within its client scope."""

    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        operation_summary="Toggle term base as default for client",
        operation_description=(
            "Toggles the default status of a term base. "
            "If already default, it is unset. If not default, any existing default "
            "for the same client is unset and this one becomes the default."
        ),
        responses={
            200: openapi.Response(description="Default status toggled"),
            404: openapi.Response(description="Not Found"),
        },
        tags=["term-base"],
    )
    def patch(self, request, term_base_id, client_id=None):
        term_base = get_object_or_404(TermBaseConfig, id=term_base_id)

        if client_id is not None and term_base.client_id != client_id:
            return ResponseBuilder.error(
                message="Term base does not belong to the specified client.",
                status_code=status.HTTP_400_BAD_REQUEST,
            ).to_response()

        with transaction.atomic():
            if term_base.is_default:
                term_base.is_default = False
                term_base.save(update_fields=["is_default", "updated_at"])
            else:
                TermBaseConfig.objects.filter(
                    client=term_base.client, is_default=True
                ).update(is_default=False)
                term_base.refresh_from_db()
                term_base.is_default = True
                term_base.save(update_fields=["is_default", "updated_at"])

        return ResponseBuilder.success(
            data=TermBaseConfigListSerializer(term_base).data,
            message="Term base default status toggled successfully",
        ).to_response()


