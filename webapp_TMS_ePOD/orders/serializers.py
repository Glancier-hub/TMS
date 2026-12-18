# orders/serializers.py
from rest_framework import serializers
from .models import Order, Trip, TripHistory, PickupStop, DeliveryStop
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

EDITABLE_ORDER_FIELDS = [
    'sender_name', 'receiver_name', 'receiver_phone',
    'product_name', 'pallet_qlt', 'dimensions', 'weight',
    'pickup_address', 'pickup_latitude', 'pickup_longitude', 'pickup_time',
    'delivery_address', 'delivery_latitude', 'delivery_longitude', 'delivery_time',
]
# ---------- Server -> App ----------
class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)

        data['role'] = self.user.role
        data['full_name'] = self.user.full_name
        return data
    
class OrderSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Order
        fields = [
            'id', 'order_code', 'product_name', 'pallet_qlt', 'dimensions', 'weight',
            'pickup_address', 'pickup_latitude', 'pickup_longitude',
            'delivery_address', 'delivery_latitude', 'delivery_longitude',
            'pickup_time', 'delivery_time',
            'receiver_name', 'receiver_phone',
            'status', 'status_display',
        ]

class OrderCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ['order_code', *EDITABLE_ORDER_FIELDS]
        extra_kwargs = {'pickup_address': {'required': True, 'allow_blank': False}}

class PickupStopSerializer(serializers.ModelSerializer):
    order_codes = serializers.SlugRelatedField(
        source='orders', many=True, read_only=True, slug_field='order_code')

    class Meta:
        model = PickupStop
        fields = ['id', 'sequence', 'name', 'latitude', 'longitude',
                  'arrived_at', 'picking_at', 'done_at', 'cargo_image', 'order_codes']


class DeliveryStopSerializer(serializers.ModelSerializer):
    order_codes = serializers.SlugRelatedField(
        source='orders', many=True, read_only=True, slug_field='order_code')
    coordinator_signed = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryStop
        fields = ['id', 'sequence', 'name', 'latitude', 'longitude',
                  'logging_at', 'delivering_at', 'done_at',
                  'signature_image', 'coordinator_name', 'coordinator_signed',
                  'coordinator_signed_at', 'order_codes']

    def get_coordinator_signed(self, obj):
        # App dùng cờ này để biết có được bấm "giao xong" chưa
        return obj.coordinator_signed_at is not None


class TripHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TripHistory
        fields = ['status_trip', 'timestamp']


class TripListSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    pickup_total = serializers.IntegerField(source='pickups.count', read_only=True)
    delivery_total = serializers.IntegerField(source='deliveries.count', read_only=True)

    class Meta:
        model = Trip
        fields = ['id', 'trip_code', 'status', 'status_display', 'weight_carrying',
                  'final_destination', 'current_pickup', 'current_delivery',
                  'pickup_total', 'delivery_total', 'created_at']


class TripDetailSerializer(TripListSerializer):
    orders = OrderSerializer(many=True, read_only=True)
    pickups = PickupStopSerializer(many=True, read_only=True)
    deliveries = DeliveryStopSerializer(many=True, read_only=True)
    histories = TripHistorySerializer(many=True, read_only=True)

    class Meta(TripListSerializer.Meta):
        fields = TripListSerializer.Meta.fields + [
            'seal_number', 'route', 'orders', 'pickups', 'deliveries', 'histories']


# ---------- App -> Server ----------
class PickupAdvanceSerializer(serializers.Serializer):
    # khớp PICKUP_NEXT trong services.py
    status = serializers.ChoiceField(choices=['wait_for_picking', 'leaving_OEM', 'in_transit'])
    seal_number = serializers.CharField(required=False, allow_blank=True)
    cargo_image = serializers.ImageField(required=False)

    def validate_cargo_image(self, f):
        if f.size > 8 * 1024 * 1024:
            raise serializers.ValidationError('Ảnh quá lớn (tối đa 8MB)')
        return f


class DeliveryAdvanceSerializer(serializers.Serializer):
    # khớp DELIVERY_NEXT trong services.py
    status = serializers.ChoiceField(choices=['arrived', 'delivered', 'completed'])


class DeliverySignatureSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryStop
        fields = ['signature_image']
        extra_kwargs = {'signature_image': {'required': True}}

    def validate_signature_image(self, f):
        if f.size > 2 * 1024 * 1024:
            raise serializers.ValidationError('Chữ ký quá lớn (tối đa 2MB)')
        return f

class UpdateStatusSerializer(serializers.Serializer):
    status = serializers.CharField()
    seal_number = serializers.CharField(required=False, allow_blank=True, default="")
    cargo_image = serializers.ImageField(required=False, allow_null=True, default=None)

class CreateTripSerializer(serializers.Serializer):
    trip_code = serializers.CharField(max_length=50)
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)

class SignEpodSerializer(serializers.Serializer):
    stop_id = serializers.IntegerField()
    signature = serializers.CharField()