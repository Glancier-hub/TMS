from rest_framework.permissions import BasePermission

class IsDriver(BasePermission):
    message = "Chỉ tài xế mới dùng được chức năng này."
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_driver())

class IsDispatcher(BasePermission):
    message = "Chỉ điều phối viên hoặc quản trị viên."
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (u.is_dispatcher() or u.is_admin_user()))