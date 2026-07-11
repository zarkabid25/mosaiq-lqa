from django.contrib import admin
from django.db import models
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
from typing import Any, Dict, List, Optional


class BaseModelAdmin(admin.ModelAdmin):
    readonly_fields = ["created_at", "updated_at"]
    list_per_page = 25
    list_max_show_all = 100
    actions = ["make_active", "make_inactive"]

    def make_active(self, request, queryset):
        updated = queryset.update(status="active")
        self.message_user(request, f"{updated} items marked as active.")

    make_active.short_description = "Mark selected items as active"

    def make_inactive(self, request, queryset):
        updated = queryset.update(status="inactive")
        self.message_user(request, f"{updated} items marked as inactive.")

    make_inactive.short_description = "Mark selected items as inactive"

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if hasattr(self, "select_related_fields"):
            qs = qs.select_related(*self.select_related_fields)
        if hasattr(self, "prefetch_related_fields"):
            qs = qs.prefetch_related(*self.prefetch_related_fields)
        return qs

    def colored_status(self, obj):
        if hasattr(obj, "status"):
            colors = {
                "active": "green",
                "inactive": "red",
                "pending": "orange",
                "completed": "blue",
            }
            color = colors.get(obj.status, "black")
            return format_html(
                '<span style="color: {};">{}</span>',
                color,
                (
                    obj.get_status_display()
                    if hasattr(obj, "get_status_display")
                    else obj.status
                ),
            )
        return "-"

    colored_status.short_description = "Status"

    def related_link(self, obj, field_name: str, display_name: str = None):
        related_obj = getattr(obj, field_name, None)
        if related_obj:
            url = reverse(
                f"admin:{related_obj._meta.app_label}_{related_obj._meta.model_name}_change",
                args=[related_obj.pk],
            )
            return format_html(
                '<a href="{}">{}</a>', url, display_name or str(related_obj)
            )
        return "-"


class TimeStampedAdmin(BaseModelAdmin):
    readonly_fields = ["created_at", "updated_at"]

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if fieldsets and "Timestamps" not in [fs[0] for fs in fieldsets]:
            fieldsets = list(fieldsets) + [
                (
                    "Timestamps",
                    {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
                )
            ]
        return fieldsets
