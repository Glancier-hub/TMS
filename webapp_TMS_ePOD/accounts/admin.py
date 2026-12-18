from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    # Hiển thị cột Username, Email, Role, Staff status, Superuser status, Active status
    list_display = ("username", "email", "role", "is_staff", "is_superuser", "is_active")
    
    # Thêm bộ lọc bên cột phải giúp Admin lọc nhanh theo Role hoặc Trạng thái
    list_filter = ("role", "is_staff", "is_superuser", "is_active")
    
    # Cho phép tìm kiếm tài khoản theo Tên đăng nhập hoặc Email
    search_fields = ("username", "email")

    # Cho phép xem và chỉnh sửa trường Role trong trang chi tiết User
    fieldsets = UserAdmin.fieldsets + (
        ("Thông tin phân quyền TMS", {"fields": ("role",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Thông tin phân quyền TMS", {"fields": ("role",)}),
    )