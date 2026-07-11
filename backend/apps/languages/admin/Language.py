from django.contrib import admin
from master_app.models import Language


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "client_code", "region", "direction", "status"]
    list_filter = ["status", "direction", "region"]
    search_fields = ["name", "code", "native_name"]
