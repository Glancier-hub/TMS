# Register your models here.
from django.contrib import admin
from .models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_code", "receiver_name", "receiver_phone", "status", "created_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("order_code", "receiver_name", "receiver_phone")
    readonly_fields = ("created_at", "updated_at")