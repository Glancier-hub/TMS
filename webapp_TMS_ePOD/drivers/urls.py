from django.urls import path
from . import views
from orders import views as order_views

urlpatterns = [
    path('', views.driver_home, name='driver_home'),
    path('drivers/order/<int:trip_id>/', views.driver_trip_detail, name='driver_trip_detail'),
]