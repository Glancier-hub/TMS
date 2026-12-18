from django.urls import path
from .import api_views as v

urlpatterns = [
    path('orders/', v.OrderListCreateView.as_view()),
    path('orders/available/', v.AvailableOrderListView.as_view()),
    path('orders/<str:order_code>/', v.OrderDetailView.as_view()),
    path('orders/<str:order_code>/route/', v.OrderRouteView.as_view()),
    path('trips/', v.TripListView.as_view()),
    path('trips/create/', v.TripCreateView.as_view()),
    path('trips/<str:trip_code>/', v.TripDetailView.as_view()),
    path('trips/<str:trip_code>/delete/', v.TripDeleteView.as_view()),
    path('coordinator/epod/pending/', v.PendingEpodListView.as_view()),
    path('coordinator/trips/<str:trip_code>/sign/', v.SignEpodView.as_view()),
]