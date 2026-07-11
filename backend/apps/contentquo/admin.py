from django.contrib import admin

from .models import ContentQuoReview, ContentQuoUpload, WebhookDelivery


@admin.register(ContentQuoUpload)
class ContentQuoUploadAdmin(admin.ModelAdmin):
    list_display = ("uuid", "client", "project", "segment_count", "created_at")
    search_fields = ("uuid", "callback_url")
    readonly_fields = ("uuid", "created_at", "updated_at")


@admin.register(ContentQuoReview)
class ContentQuoReviewAdmin(admin.ModelAdmin):
    list_display = ("uuid", "job", "last_status", "terminal_at", "created_at")
    search_fields = ("uuid",)
    readonly_fields = ("uuid", "created_at", "updated_at")


@admin.register(WebhookDelivery)
class WebhookDeliveryAdmin(admin.ModelAdmin):
    list_display = (
        "uuid", "review", "event_type", "status", "attempt", "response_code", "created_at",
    )
    list_filter = ("event_type", "status")
    search_fields = ("uuid",)
    readonly_fields = ("uuid", "created_at", "delivered_at")
