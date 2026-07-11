from django.contrib import admin

from apps.audible_s3.models import AudibleS3Delivery, AudibleS3Object


@admin.register(AudibleS3Object)
class AudibleS3ObjectAdmin(admin.ModelAdmin):
    list_display = ("uuid", "filename", "state", "src_lang", "trg_lang", "bucket", "downloaded_at")
    list_filter = ("state", "src_lang", "trg_lang", "bucket")
    search_fields = ("uuid", "s3_key", "ulid", "book_title", "filename", "etag")
    date_hierarchy = "created_at"


@admin.register(AudibleS3Delivery)
class AudibleS3DeliveryAdmin(admin.ModelAdmin):
    list_display = ("id", "audible_object", "state", "corrected_verified", "errors_verified", "survey_verified", "delivered_at")
    list_filter = ("state",)
    search_fields = ("corrected_key", "errors_key", "survey_key")
