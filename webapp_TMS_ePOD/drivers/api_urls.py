from django.urls import path
from . import api_views

urlpatterns = [
    path('driver/trips/available/', api_views.AvailableTripList.as_view()),
    path('driver/trips/', api_views.MyTripList.as_view()),
    path('driver/trips/<str:trip_code>/', api_views.MyTripDetail.as_view()),
    path('driver/trips/accept/<str:trip_code>/', api_views.AcceptTripAPIView.as_view()),
    path('driver/trips/<str:trip_code>/update/', api_views.UpdateStatusAPIView.as_view()),
]