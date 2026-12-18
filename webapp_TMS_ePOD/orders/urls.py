from django.urls import path
from . import views

urlpatterns = [
    # 1. Trang danh sách (Manager Dashboard)
    path('dashboard/', views.manager_order_list, name='manager_order_list'),
    
    # 2. Trang tạo đơn mới
    path('create/', views.manager_create_order, name='manager_create_order'),
    
    # 3. Trang chi tiết đơn hàng (Nhận tham số order_code)
    path('detail/<str:order_code>/', views.manager_order_detail, name='manager_order_detail'),
    
    # 4. Trang tài xế
    path('claim/', views.claim_order, name='claim_order'),
    path('order/<int:order_id>/reject/', views.reject_order, name='reject_order'),
    # 5. Trang xoá đơn hàng
    path('delete/<str:order_code>/', views.manager_delete_order, name='manager_delete_order'),
    # 6. Trang danh sách chuyến
    path('trip_list/', views.manager_trip_list, name='manager_trip_list'),
    # 7. Trang tạo chuyến
    path('trip/create/', views.manager_create_trip, name='manager_create_trip'),
    # 8. Trang chi tiết chuyến
    path('trip/<str:trip_code>/', views.manager_trip_detail, name='manager_trip_detail'),
    # 9. Trang xác nhận chuyến
    path('trip/claim/', views.claim_trip, name='claim_trip'),
    # 10. Trang xoá chuyến
    path('trip/delete/<str:trip_code>/', views.manager_delete_trip, name='manager_delete_trip'),
    # 11. Trang từ chối chuyến
    path('trip/<int:trip_id>/reject/', views.reject_trip, name='reject_trip'),
]