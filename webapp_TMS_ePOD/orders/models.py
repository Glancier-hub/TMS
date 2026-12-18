from datetime import datetime
from django.db import models
from django.conf import settings
Kho_Noi_Bai = [
            ('ALS Nội Bài', 'Kho ALSC'),
            ('Vietinbank Nội Bài', 'Kho NCTS'),
            ('ACSV Nội Bài', 'Kho ACSV'),
        ]

def pickup_cargo_path(instance, filename):
    now = datetime.now()
    return f"trips/{now.month:02d}_{now.year}/{instance.trip.trip_code}/pickups/diem_{instance.sequence}.jpg"

def delivery_sig_path(instance, filename):
    now = datetime.now()
    return f"trips/{now.month:02d}_{now.year}/{instance.trip.trip_code}/signatures/kho_{instance.sequence}.png"

def delivery_epod_pdf_path(instance, filename):
    now = datetime.now()
    return f"trips/{now.month:02d}_{now.year}/{instance.trip.trip_code}/ePOD/{filename}"


class Order(models.Model):
    Trang_Thai = [
        ("available", "Đã tạo đơn- Chờ nhận đơn"),
        ("confirmed", "Đơn hàng đang được pick"),
        ("at_OEM", "Đơn hàng đã được pick"),
        ("in_transit", "Đang giao"),
        ("completed", "Đã giao"),
        ("exception", "Gặp sự cố"),
        ("cancelled", "Đã hủy"),
    ]
    trip = models.ForeignKey('Trip', on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    order_code = models.CharField(max_length= 50, unique = True, verbose_name="Mã đơn hàng")
    product_name = models.CharField(max_length=50,blank= True, null = True, verbose_name= "Loại hàng")
    pallet_qlt = models.CharField(max_length=50, blank= True, null = True, verbose_name="Số lượng pallet")
    dimensions = models.CharField(max_length=100,blank= True, null = True, verbose_name= "Kích thước pallet")
    weight = models.FloatField(max_length= 50,blank= True, null = True, verbose_name= "Trọng lượng")
    pickup_address = models.TextField(max_length= 100,blank= True, null = True, verbose_name= "Địa điểm lấy hàng")
    pickup_latitude = models.FloatField(max_length= 50,blank= True, null = True, verbose_name= "Kinh độ địa điểm lấy hàng")
    pickup_longitude = models.FloatField(max_length= 50,blank= True, null = True, verbose_name= "Vĩ độ địa điểm lấy hàng")
    delivery_address = models.TextField(max_length= 100,choices=Kho_Noi_Bai, default='ALS Nội Bài', verbose_name= "Địa điểm giao hàng")
    delivery_latitude = models.FloatField(max_length= 50,blank= True, null = True, verbose_name= "Kinh độ địa điểm giao hàng")
    delivery_longitude = models.FloatField(max_length= 50,blank= True, null = True, verbose_name= "Vĩ độ địa điểm giao hàng")
    pickup_time = models.DateTimeField(max_length= 50,blank= True, null = True, verbose_name= "Thời gian cần lấy hàng")
    delivery_time = models.DateTimeField(max_length= 50,blank = True, null = True, verbose_name= "Thời gian cần được giao")
    sender_name = models.CharField(max_length=100)
    receiver_name = models.CharField(max_length=100)
    receiver_phone = models.CharField(max_length=20)
    receiver_address = models.TextField()
    status = models.CharField(max_length=20, choices = Trang_Thai, default="available")
    confirmed_at = models.DateTimeField(null=True, blank=True) 
    at_OEM_at = models.DateTimeField(null=True, blank = True)    # Thời gian điều phối/nhận đơn
    in_transit_at = models.DateTimeField(null=True, blank=True)    # Thời gian bắt đầu chạy
    completed_at = models.DateTimeField(null=True, blank=True)     # Thời gian hoàn tất
    is_exception = models.DateTimeField(null = True, blank = True)
    exception_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Cập nhật lần cuối")
    class Meta:
        ordering = ["-created_at"]
    def __str__(self):
        return f"{self.order_code} ({self.get_status_display()})"

class Trip(models.Model):
    Trang_Thai = [
        ("waiting", "Đang chờ"),
        ("picking", "Xe đang đi lấy hàng"),
        ("at_OEM", "Xe đã đến nhà máy"),
        ("wait_for_picking", "Xe đang lấy hàng"),
        ("leaving_OEM", "Xe rời khỏi nhà máy"),
        ("in_transit", "Xe đang giao hàng"),
        ("arrived", "Xe vào điểm giao"),
        ("delivered", "Xe giao hàng xong"),
        ("completed", "Xe đã ký bàn giao"),
    ]
    driver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,on_delete=models.SET_NULL, related_name='driven_trips')
    trip_code = models.CharField(max_length=50, unique=True, verbose_name="Mã chuyến đi")
    weight_carrying = models.FloatField(max_length=50, blank=True, null=True, verbose_name="Tổng trọng lượng")
    seal_number = models.CharField(max_length=255, null= True, blank=True)
    status = models.CharField(max_length=20, choices=Trang_Thai, default="waiting")
    final_destination = models.CharField(max_length=255, default='ALS Nội Bài', verbose_name="Tuyến đường giao")
    final_destination_latitude = models.FloatField(max_length=50, blank=True, null=True, verbose_name="Kinh độ điểm đến cuối cùng")
    final_destination_longitude = models.FloatField(max_length=50, blank=True, null=True, verbose_name="Vĩ độ điểm đến cuối cùng")
    picking_at = models.DateTimeField(null=True, blank=True)
    at_OEM_at = models.DateTimeField(null=True, blank=True)
    wait_for_picking_at = models.DateTimeField(null=True, blank=True)
    leaving_OEM_at = models.DateTimeField(null=True, blank=True)
    in_transit_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    current_pickup = models.PositiveSmallIntegerField(default=1)   # đang ở điểm lấy thứ mấy
    current_delivery = models.PositiveBigIntegerField(default=1)
    route = models.JSONField(null=True,blank=True)
    class Meta:
        ordering = ["-created_at"]
    def __str__(self):
        return f"{self.trip_code} ({self.get_status_display()})"
class TripHistory(models.Model):
    trip = models.ForeignKey('Trip', on_delete = models.CASCADE, related_name='histories')
    status_trip = models.CharField(max_length=255, null = True, blank= True)
    timestamp = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-timestamp']
    def __str__(self):
        return f"{self.trip.trip_code} ({self.status_trip})"
class PickupStop(models.Model):
    trip = models.ForeignKey(Trip, related_name='pickups', on_delete=models.CASCADE)
    orders = models.ManyToManyField(Order, blank=True, related_name='pickup_stops')
    sequence = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=255)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)   # bấm "đã đến"
    picking_at = models.DateTimeField(null=True, blank=True)   # bấm "đang lấy hàng"
    done_at = models.DateTimeField(null=True, blank=True)      # bấm "lấy xong"
    cargo_image = models.ImageField(upload_to=pickup_cargo_path, null=True, blank=True)

    class Meta:
        ordering = ['sequence']
        unique_together = [('trip', 'sequence')]
class DeliveryStop(models.Model):
    trip = models.ForeignKey(Trip, related_name="deliveries", on_delete=models.CASCADE)
    orders = models.ManyToManyField(Order, blank= True, related_name='delivery_stops')
    sequence = models.PositiveBigIntegerField()
    name = models.CharField(max_length=255)
    latitude = models.FloatField(null= True, blank= True)
    longitude = models.FloatField(null=True, blank=True)
    logging_at = models.DateTimeField(null=True, blank=True)
    delivering_at = models.DateTimeField(null=True, blank=True)
    done_at = models.DateTimeField(null= True, blank= True)
    signature_image = models.ImageField(upload_to=delivery_sig_path, blank=True, null=True, verbose_name="Chữ ký điện tử ePOD")
    coordinator_name = models.CharField(max_length=100, blank=True, null=True, verbose_name="Tên điều phối viên")
    coordinator_signature = models.ImageField(upload_to=delivery_sig_path, blank=True, null=True, verbose_name="Chữ ký điều phối")
    coordinator_signed_at = models.DateTimeField(blank=True, null=True, verbose_name="Thời gian điều phối ký")
    epod_pdf = models.FileField(upload_to=delivery_epod_pdf_path, blank=True, null=True, verbose_name="Tệp PDF ePOD chuẩn hóa")
    class Meta:
        ordering = ['sequence']
        unique_together = [('trip', 'sequence')]
