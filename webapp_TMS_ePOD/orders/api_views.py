from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView
from orders import services
from orders.models import Order, Trip
from orders.serializers import *


class IsDispatcher(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        return u.is_admin_user() or u.role == 'DISPATCHER'


class OrderListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsDispatcher]
    def get_serializer_class(self):
        return OrderCreateSerializer if self.request.method == 'POST' else OrderSerializer
    def get_queryset(self):
        qs = services.list_orders().select_related('trip')
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('trip'):
            qs = qs.filter(trip__trip_code=p['trip'])
        if p.get('q'):
            qs = qs.filter(order_code__icontains=p['q'])
        return qs

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        try:
            pickup = self._coords(data, 'pickup')       # thiếu tọa độ thì tự geocode từ địa chỉ
            delivery = self._coords(data, 'delivery')
            order = services.create_order(
                pickup_coordinates=pickup, delivery_coordinates=delivery, **data)
        except (services.DuplicateOrderCodeError, services.GeocodingError) as e:
            return Response({'detail': str(e)}, status=400)
        return Response(OrderSerializer(order).data, status=201)

    def _coords(self, data, prefix):
        lat = data.pop(f'{prefix}_latitude', None)
        lng = data.pop(f'{prefix}_longitude', None)
        if lat is not None and lng is not None:
            return lat, lng
        address = data.get(f'{prefix}_address')
        if not address:
            return None, None
        return services.address_to_coordinates(address, services.locationiq_key)

class OrderDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = OrderSerializer
    permission_classes = [IsDispatcher]
    lookup_field = 'order_code'
    queryset = Order.objects.select_related('trip')

    def perform_update(self, serializer):
        if serializer.instance.trip_id is not None:       # đơn đã vào chuyến thì không sửa
            raise ValidationError({'detail': 'Đơn đã thuộc một chuyến, không thể sửa.'})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.trip_id is not None:
            raise ValidationError({'detail': 'Đơn đã thuộc một chuyến, không thể xóa.'})
        services.delete_order(instance.order_code)

class AvailableOrderListView(generics.ListAPIView):
    serializer_class = OrderSerializer
    permission_classes = [IsDispatcher]

    def get_queryset(self):
        return services.get_available_orders()

class OrderRouteView(APIView):
    permission_classes = [IsDispatcher]

    def get(self, request, order_code):
        try:
            order = services.get_order_by_code(order_code)
        except services.OrderNotFoundError as e:
            return Response({'detail': str(e)}, status=404)
        path, distance = services.get_order_route(order)
        return Response({'order_code': order.order_code, 'path': path, 'distance': distance})

# ---------- Chuyến đi ----------
class TripListView(generics.ListAPIView):
    serializer_class = TripListSerializer
    permission_classes = [IsDispatcher]

    def get_queryset(self):
        qs = (services.list_trips().select_related('driver')
              .prefetch_related('pickups', 'deliveries'))
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('driver'):
            qs = qs.filter(driver_id=p['driver'])
        return qs

class TripCreateView(APIView):
    permission_classes = [IsDispatcher]
    parser_classes = [JSONParser]

    def post(self, request):
        ser = CreateTripSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                trip = services.create_trip_from_orders(
                    ser.validated_data['trip_code'], ser.validated_data['order_ids'])
        except (services.TripValidationError, services.DuplicateOrderCodeError) as e:
            return Response({'detail': str(e)}, status=400)
        return Response(TripDetailSerializer(trip, context={'request': request}).data, status=201)

class TripDetailView(generics.RetrieveAPIView):
    serializer_class = TripDetailSerializer
    permission_classes = [IsDispatcher]
    lookup_field = 'trip_code'

    def get_queryset(self):
        return (Trip.objects.select_related('driver')
                .prefetch_related('orders', 'pickups', 'deliveries', 'histories'))

class TripDeleteView(generics.DestroyAPIView):
    permission_classes = [IsDispatcher]
    lookup_field = 'trip_code'
    queryset = Trip.objects.all()

    def perform_destroy(self, instance):
        if instance.status != 'waiting' or instance.driver_id is not None:
            raise ValidationError({'detail': 'Chuyến đã có tài xế nhận, không thể xóa.'})
        services.delete_trip(instance.trip_code)

# ---------- Ký ePOD (điều phối) ----------
class PendingEpodListView(generics.ListAPIView):
    serializer_class = TripDetailSerializer
    permission_classes = [IsDispatcher]

    def get_queryset(self):
        return (Trip.objects.filter(status='delivered').select_related('driver')
                .prefetch_related('orders', 'pickups', 'deliveries', 'histories'))

class SignEpodView(APIView):
    permission_classes = [IsDispatcher]
    parser_classes = [JSONParser]

    @transaction.atomic
    def post(self, request, trip_code):
        trip = get_object_or_404(Trip, trip_code=trip_code)
        ser = SignEpodSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            stop = services.sign_stop_epod(
                request.user, trip,
                ser.validated_data['stop_id'], ser.validated_data['signature'])
        except services.OrderNotFoundError as e:
            return Response({'detail': str(e)}, status=404)
        except (services.InvalidStatusTransitionError, services.TripValidationError) as e:
            return Response({'detail': str(e)}, status=400)
        return Response(DeliveryStopSerializer(stop, context={'request': request}).data)
    