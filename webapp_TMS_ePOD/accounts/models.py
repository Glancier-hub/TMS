import os
import re
from unicodedata import normalize
from django.contrib.auth.models import AbstractUser
from django.db import models

def clean_folder_name(text):
    if not text:
        return "Driver"
    text = normalize('NFKD', text).encode('ascii', 'ignore').decode('utf-8')
    return re.sub(r'[^a-zA-Z0-9]', '', text)

def driver_media_path(instance, filename, prefix):
    ext = os.path.splitext(filename)[1].lower() or ".jpg"
    name_str = clean_folder_name(instance.full_name)
    phone_str = instance.username 
    return f"drivers/{name_str}_{phone_str}/{prefix}{ext}"

def avatar_upload_path(instance, filename):
    return driver_media_path(instance, filename, "avatar")

def id_front_upload_path(instance, filename):
    return driver_media_path(instance, filename, "CCCD mặt trước")

def id_back_upload_path(instance, filename):
    return driver_media_path(instance, filename, "CCCD mặt sau")


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Quản trị viên"
        DISPATCHER = "DISPATCHER", "Điều phối viên"
        DRIVER = "DRIVER", "Tài xế"

    class Gender(models.TextChoices):
        MALE = "NAM", "Nam"
        FEMALE = "NU", "Nữ"

    role = models.CharField(
        max_length=20, 
        choices=Role.choices, 
        default=Role.DISPATCHER
    )

    # --- THÔNG TIN CHI TIẾT TÀI XẾ ---
    full_name = models.CharField(max_length=255, blank=True, null=True, verbose_name="Họ và tên")
    dob = models.DateField(blank=True, null=True, verbose_name="Ngày tháng năm sinh")
    gender = models.CharField(max_length=10, choices=Gender.choices, default=Gender.MALE, verbose_name="Giới tính")
    id_card_number = models.CharField(max_length=20, blank=True, null=True, verbose_name="Số CCCD")
    address = models.CharField(max_length=255, blank=True, null=True, verbose_name="Địa chỉ thường trú")
    id_card_front_image = models.ImageField(upload_to=id_front_upload_path, blank=True, null=True, verbose_name="Ảnh CCCD mặt trước")
    id_card_back_image = models.ImageField(upload_to=id_back_upload_path, blank=True, null=True, verbose_name="Ảnh CCCD mặt sau")
    avatar_image = models.ImageField(upload_to=avatar_upload_path, blank=True, null=True, verbose_name="Ảnh thẻ")

    def is_admin_user(self):
        """Kiểm tra xem user có phải Admin hệ thống (bao gồm superuser) không"""
        return self.is_superuser or self.role == self.Role.ADMIN

    def is_dispatcher(self):
        """Kiểm tra xem user có phải Điều phối viên không"""
        return self.role == self.Role.DISPATCHER and not self.is_superuser

    def is_driver(self):
        """Kiểm tra xem user có phải Tài xế không"""
        return self.role == self.Role.DRIVER

    def save(self, *args, **kwargs):
        """Tự động chuyển role thành ADMIN nếu user tạo bằng lệnh createsuperuser (is_superuser=True)"""
        if self.is_superuser and self.role != self.Role.ADMIN:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)



