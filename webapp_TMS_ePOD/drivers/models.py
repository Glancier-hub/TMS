from django.db import models
from django.conf import settings

def checkin_trip_media_path(instance, filename):
    return f"legacy/{filename}"

Kho_Noi_Bai = [
    ('ALSC', 'Kho ALSC'),
    ('NCTS', 'Kho NCTS'),
    ('ACSV', 'Kho ACSV'),
]

GENDER_CHOICES = [
    ('male', 'Nam'),
    ('female', 'Nữ'),
]

class DriverCheckin(models.Model):
    # Liên kết với Tài khoản người dùng (nếu có)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name='driver_checkins',verbose_name="Tài khoản Tài xế"
)
    
    # Thông tin vận chuyển & Kho
    select_warehouse = models.CharField(max_length=20, choices=Kho_Noi_Bai, null=True, verbose_name="Kho Nội Bài")
    trip = models.ForeignKey('orders.Trip', on_delete=models.CASCADE,blank=True, null= True, related_name='driver_checkins', verbose_name="Chuyến")
    
    # Thông tin cá nhân Tài xế 
    driver_name = models.CharField(max_length=100, verbose_name="Họ và tên tài xế")
    phone_number = models.CharField(max_length=15, verbose_name="Số điện thoại")
    id_name = models.CharField(max_length=20, verbose_name="Số CCCD")
    dob = models.DateField(blank=True, null=True, verbose_name="Ngày tháng năm sinh")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='male', verbose_name="Giới tính")
    permanent_address = models.TextField(blank=True, null=True, verbose_name="Địa chỉ thường trú")
    
    # Hình ảnh Hồ sơ cá nhân (Mới bổ sung)
    avatar_image = models.ImageField(upload_to='driver_avatars/', blank=True, null=True, verbose_name="Ảnh thẻ tài xế")
    id_card_front_image = models.ImageField(upload_to='driver_cccd/', blank=True, null=True, verbose_name="Ảnh mặt trước CCCD")
    id_card_back_image = models.ImageField(upload_to='driver_cccd/', blank=True, null=True, verbose_name="Ảnh mặt sau CCCD")

    # Thông tin Xe & Hàng hóa
    license_plate = models.CharField(max_length=20, verbose_name="Biển số xe")
    seal_number = models.CharField(max_length=50, verbose_name="Số Seal")
    order_number = models.CharField(max_length=15, verbose_name="Số đơn hàng đã nhận")
    cargo_image = models.ImageField(upload_to='cargo_images/', blank=True, null=True, verbose_name="Hình ảnh số hàng đã nhận")

    # Xử lý Sự cố & Delay
    is_delayed = models.BooleanField(default=False, verbose_name="Cảnh báo giao trễ")
    delay_reason = models.TextField(blank=True, null=True, verbose_name="Lý do giao trễ")
    delayed_at = models.DateTimeField(blank=True, null=True, verbose_name="Thời gian cảnh báo giao trễ")

    # Chứng từ điện tử ePOD
    signature_image = models.ImageField(upload_to='signatures/', blank=True, null=True, verbose_name="Chữ ký điện tử ePOD")
    coordinator_name = models.CharField(max_length=100, blank=True, null=True, verbose_name="Tên điều phối viên")
    coordinator_signature = models.ImageField(upload_to='signatures/coordinators/', blank=True, null=True, verbose_name="Chữ ký điều phối")
    coordinator_signed_at = models.DateTimeField(blank=True, null=True, verbose_name="Thời gian điều phối ký")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Cập nhật lần cuối")

    def __str__(self):
        return f"{self.driver_name} - Chuyến {self.trip.trip_code if self.trip.trip_code else 'Chưa gán'}"