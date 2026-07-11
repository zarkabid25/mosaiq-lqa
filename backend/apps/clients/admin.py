# apps/clients/admin.py
from django.contrib import admin
from django.utils.html import format_html
from django.contrib.auth import get_user_model

from .models import Client, ClientProfile, CustomerUser

User = get_user_model()


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "created_at", "customer_count")
    list_filter = ("is_active", "created_at")
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)

    def customer_count(self, obj):
        count = obj.customer_users.count()
        return format_html(f"<b>{count}</b> user" + ("s" if count != 1 else ""))

    customer_count.short_description = "Users"


@admin.register(ClientProfile)
class ClientProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "client", "is_primary", "is_deleted", "created_at")
    list_filter = ("is_primary", "is_deleted", "created_at", "client")
    search_fields = (
        "user__username",
        "user__email",
        "client__name",
    )
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)

    fieldsets = (
        ("Relations", {"fields": ("user", "client")}),
        ("Profile", {"fields": ("is_primary",)}),
        ("Status", {"fields": ("is_deleted",), "classes": ("collapse",)}),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )


@admin.register(CustomerUser)
class CustomerUserAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "client",
        "full_name",
        "is_active",
        "has_password",
        "invitation_status",
        "date_joined",
    )
    list_filter = (
        "client",
        "is_active",
        "invitation_sent_at",
        "date_joined",
    )
    search_fields = (
        "email",
        "full_name",
        "client__name",
    )
    readonly_fields = (
        "date_joined",
        "updated_at",
        "invitation_sent_at",
        "invitation_expires_at",
    )
    ordering = ("-date_joined",)

    fieldsets = (
        ("Account", {"fields": ("email", "client", "full_name", "is_active")}),
        (
            "Invitation",
            {
                "fields": (
                    "invitation_token",
                    "invitation_sent_at",
                    "invitation_expires_at",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            "Security",
            {
                "fields": ("password",),
                "description": "Leave blank to keep current password (not shown for security)",
            },
        ),
        (
            "Timestamps",
            {
                "fields": ("date_joined", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )

    # Fix: Tell Django these are display methods
    def has_password(self, obj):
        has = obj.has_usable_password()
        return format_html(
            (
                '<span style="color:{}">Yes</span>'
                if has
                else '<span style="color:gray">No</span>'
            ),
            "green" if has else "red",
        )

    has_password.boolean = True
    has_password.short_description = "Has Password"

    def invitation_status(self, obj):
        if not obj.invitation_token:
            return "—"
        if obj.has_usable_password():
            return "Accepted"
        if obj.is_invitation_expired():
            return "Expired"
        return "Pending"

    invitation_status.short_description = "Invitation"

    # Optional: Make email clickable
    def email_link(self, obj):
        return format_html('<a href="mailto:{}">{}</a>', obj.email, obj.email)

    email_link.short_description = "Email"
