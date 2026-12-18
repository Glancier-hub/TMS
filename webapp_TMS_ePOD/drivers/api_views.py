# drivers/api_views.py
from urllib import request

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView
from urllib3 import request

from drivers.permissions import IsDriver
from . import services,views
from orders.models import Trip, DeliveryStop
from orders.serializers import *

class MeView(APIView):
    def get(self, request):
        u = request.user
        return Response({
            'id': u.id,
            'username': u.username,
            'full_name': u.full_name or u.get_full_name() or u.username,
            'role': 'ADMIN' if u.is_admin_user() else u.role,
        })

class AvailableTripList(generics.ListAPIView):
    serializer_class = TripListSerializer
    permission_classes = [IsDriver]

    def get_queryset(self):
        return Trip.objects.filter(driver__isnull=True, status='waiting')  # chỉnh status cho đúng với bạn

    
class MyTripList(generics.ListAPIView):
    serializer_class = TripListSerializer

    def get_queryset(self):
        return (Trip.objects.filter(driver=self.request.user)
                .prefetch_related('pickups', 'deliveries'))

#HÀM API NHẬN ĐƠN
class AcceptTripAPIView(APIView):
    permission_classes = [IsDriver]

    @transaction.atomic
    def post(self, request, trip_code):
        trip = get_object_or_404(Trip, trip_code=trip_code)
        info = services.build_driver_info(request.user, trip, license_plate=request.data.get('license_plate', ''))
        try:
            services.accept_trip(
                trip=trip,
                user = request.user, 
                driver_info=info)
        except services.TripServiceError as e:
            return Response({'detail': str(e)}, status=400)
        return Response({"ok": True})


class MyTripDetail(generics.RetrieveAPIView):
    serializer_class = TripDetailSerializer
    lookup_field = 'trip_code'

    def get_queryset(self):
        return (Trip.objects.filter(driver=self.request.user)
                .prefetch_related('orders', 'pickups', 'deliveries', 'histories'))

    def retrieve(self, request, *args, **kwargs):
        trip = self.get_object()
        ctx = views._build_context(request.user, trip)
        return Response(TripDetailSerializer(trip, context={'request': request, **ctx}).data)

#HÀM API CẬP NHẬT TRẠNG THÁI LẤY/GIAO HÀNG
class UpdateStatusAPIView(APIView):
    permission_classes = [IsDriver]

    @transaction.atomic
    def post(self, request, trip_code):
        trip = get_object_or_404(Trip, trip_code=trip_code, driver=request.user)
        info = services.build_driver_info(request.user, trip)
        data = UpdateStatusSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        new_status = data.validated_data["status"]
        seal_number = data.validated_data["seal_number"]
        cargo_image = data.validated_data["cargo_image"]
        if not new_status:
            return Response({"detail": "Thiếu trạng thái."}, status=400)
        try:
            services.update_trip_status(
                trip=trip,
                user = request.user,
                driver_info=info,
                new_status=new_status,
                seal_number=seal_number,
                cargo_image=cargo_image)
        except services.TripServiceError as e:
            return Response({'detail': str(e)}, status=400)
        return Response({"ok": True})


    
