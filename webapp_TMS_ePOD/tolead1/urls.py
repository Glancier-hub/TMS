from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import CustomTokenObtainPairView, TokenObtainPairView, TokenRefreshView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),

    # API cho Flutter: đặt TRƯỚC path('') của accounts cho chắc
    path('api/v1/auth/login/', CustomTokenObtainPairView.as_view()),
    path('api/v1/auth/refresh/', TokenRefreshView.as_view()),
    path('api/v1/', include('drivers.api_urls')),
    path('api/v1/', include('orders.api_urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema')),

    # Webapp hiện tại, giữ nguyên
    path('', include('accounts.urls')),
    path('orders/', include('orders.urls')),
    path('drivers/', include('drivers.urls')),
    path('api-auth/', include('rest_framework.urls')),  # có thể giữ, không hại gì
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)