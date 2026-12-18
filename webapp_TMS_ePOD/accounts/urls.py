from django.urls import path
from . import views

urlpatterns = [
    path('', views.role_selection_view, name='role_selection'),
    path('register/', views.register_view, name='register'),
    path('change-password/', views.change_password_view, name='change_password'),
    path('login/<str:role_type>/', views.custom_login_view, name='custom_login'),
    path('logout/', views.logout_view, name='logout'),
]