from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from apps.common.utils.response import ResponseBuilder


class StandardPagination(PageNumberPagination):
    """
    Standard pagination with consistent response format
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        """
        Return a paginated style response with standardized format
        """
        pagination_info = {
            "current_page": self.page.number,
            "page_size": self.page.paginator.per_page,
            "total_pages": self.page.paginator.num_pages,
            "total_items": self.page.paginator.count,
            "has_next": self.page.has_next(),
            "has_previous": self.page.has_previous(),
            "next_page": self.page.next_page_number() if self.page.has_next() else None,
            "previous_page": (
                self.page.previous_page_number() if self.page.has_previous() else None
            ),
        }

        return ResponseBuilder.success(
            data=data, message="Data retrieved successfully", pagination=pagination_info
        ).to_response()
