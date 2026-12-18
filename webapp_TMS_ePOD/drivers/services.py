import base64
from attr import dataclass
from django.db import transaction
from django.utils import timezone
from django.core.files.base import ContentFile
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from numpy import info
from urllib3 import request
from orders.models import Order,Trip, TripHistory, DeliveryStop
from .models import DriverCheckin 
from orders.services import (build_pickups,build_deliveries, pickup_context, advance_pickup,PICKUP_NEXT,delivery_context,advance_delivery,DELIVERY_NEXT, InvalidStatusTransitionError)
from orders.services import generate_epod_pdf_for_stop
from collections import defaultdict

def notify_dispatch_team(trip, driver_name, phone, id, reason):
    print(f"[Cảnh báo giao hàng trễ] Chuyến #{trip.trip_code} bị hoãn")
    print(f" Tài xế: {driver_name} ({phone}) - Lý do: {reason}")

class TripServiceError(Exception):
    pass

STATUS_RULES = {
    "picking":          ("confirmed",  "picking_at",          "Xe bắt đầu đi lấy hàng lúc {t}"),
    "at_OEM":           ("confirmed",  "at_OEM_at",           "Xe đến nhà máy lúc {t}"),
    "wait_for_picking": ("confirmed",  "wait_for_picking_at", "Xe đi lấy hàng lúc {t}"),
    "leaving_OEM":      ("at_OEM",     "leaving_OEM_at",      "Xe rời khỏi nhà máy lúc {t}"),
    "in_transit":       ("in_transit", "in_transit_at",       "Xe bắt đầu giao lúc {t}"),
    "arrived":          ("in_transit", "arrived_at",          "Xe đến điểm giao tại kho lúc {t}"),
    "delivered":        ("in_transit", "delivered_at",        "Xe giao hàng xong lúc {t}"),
    "completed":        ("completed",  "completed_at",        "Xe đã kí bàn giao lúc {t}, đơn hàng đã được hoàn tất"),
}

def now_text() -> str:
    return timezone.localtime().strftime("%H:%M %d/%m/%Y")

@dataclass
class DriverInfo:
    name: str
    phone: str
    id_name: str
    license_plate: str

def build_driver_info(user, trip, *, driver_name="", phone_number="",
                      id_name="", license_plate="") -> DriverInfo:
    """Gộp thông tin tài xế theo thứ tự ưu tiên: hồ sơ user > dữ liệu form > mặc định."""
    
    return DriverInfo(
        name=(getattr(user, "full_name", None) or "").strip() or driver_name or user.username,
        phone=phone_number or user.username,
        id_name=id_name or getattr(user, "id_card_number", "") or "",
        license_plate=license_plate or (DriverCheckin.objects.filter(user=user).exclude(license_plate="").order_by("-id").first().license_plate) or getattr(trip, "license_plate", "") or "",
    )

def _get_or_create_checkin(trip, user, info: DriverInfo) -> DriverCheckin:
    """Tìm check-in của tài xế cho chuyến này, chưa có thì tạo."""
    checkin = (DriverCheckin.objects.filter(trip=trip, user=user).last()
               or DriverCheckin.objects.filter(trip=trip, user__role="DRIVER").last())
    if checkin is None:
        return DriverCheckin.objects.create(
            user=user, trip=trip,
            driver_name=info.name, phone_number=info.phone,
            id_name=info.id_name, license_plate=info.license_plate,
        )
    if user.is_driver():  # đồng bộ lại tên/SĐT nếu trước đó lưu nhầm
        checkin.driver_name = info.name
        checkin.phone_number = info.phone
        if info.license_plate:
            checkin.license_plate = info.license_plate
    return checkin

def get_saved_plate(user) -> str:
    """Biển số lần check-in gần nhất của tài xế (để điền sẵn vào form)."""
    latest = (DriverCheckin.objects.filter(user=user)
              .exclude(license_plate="").order_by("-id").first())
    return latest.license_plate if latest else ""

def order_by_trip(trip):
    return Order.objects.filter(trip=trip).order_by('id')

def get_last_checkin(trip):
    return DriverCheckin.objects.filter(trip=trip).last()

def decode_image_data_url(data):
    """'data:image/png;base64,....' -> (bytes, 'png'). Ném TripServiceError nếu sai định dạng."""
    if not data or "data:image" not in data:
        raise TripServiceError("Chưa có chữ ký.")
    try:
        header, payload = data.split(";base64,", 1)
        return base64.b64decode(payload), header.split("/")[-1]
    except ValueError:  # gồm cả binascii.Error
        raise TripServiceError("Chữ ký không hợp lệ.")

def group_orders_by_address(orders) -> dict:
    groups = defaultdict(list)
    for order in orders:
        groups[order.delivery_address or "Chưa cập nhật kho"].append(order)
    return groups

#Nghiệp vụ chính
@transaction.atomic
def accept_trip(*, trip, user, driver_info: DriverInfo):
    """Tài xế nhận chuyến: tạo check-in, đồng bộ thông tin sang chuyến, dựng điểm lấy/giao."""
    DriverCheckin.objects.create(
        user=user, trip=trip,
        driver_name=driver_info.name, phone_number=driver_info.phone,
        id_name=driver_info.id_name, license_plate=driver_info.license_plate,
    )
    trip.driver = user  # MỚI: để API "Chuyến của tôi" (lọc theo trip.driver) thấy được chuyến này
    trip.driver_name = driver_info.name
    trip.phone_number = driver_info.phone
    trip.license_plate = driver_info.license_plate
    trip.id_name = driver_info.id_name
    trip.status = "picking"
    trip.save()
    order_by_trip(trip).update(status='confirmed')
    return trip

def _apply_simple_transition(trip, new_status):
    rule = STATUS_RULES.get(new_status)
    if rule is None:
        raise TripServiceError(f"Trạng thái '{new_status}' không hợp lệ.")
    order_status, time_field, notice_template = rule

    order_by_trip(trip).update(status=order_status)
    trip.status = new_status
    setattr(trip, time_field, timezone.now())
    trip.save()
    TripHistory.objects.create(trip=trip, status_trip=notice_template.format(t=now_text()))


@transaction.atomic
def update_trip_status(*, trip, user, driver_info: DriverInfo, new_status="",
                       seal_number="", cargo_image=None):
    """
    Cập nhật trạng thái / seal / ảnh lô hàng.
    Ném InvalidStatusTransitionError hoặc TripServiceError khi sai quy tắc
    (toàn bộ thay đổi trong hàm này được hoàn tác).
    """
    checkin = _get_or_create_checkin(trip, user, driver_info)

    pickup_flow = (trip.pickups.exists() and trip.status in PICKUP_NEXT and new_status == PICKUP_NEXT[trip.status])
    delivery_flow = (trip.deliveries.exists() and trip.status in DELIVERY_NEXT and new_status == DELIVERY_NEXT[trip.status])
    
    if pickup_flow:
        advance_pickup(trip, new_status, seal_number, cargo_image)
    elif delivery_flow:
        advance_delivery(trip, new_status)
    elif new_status:
        _apply_simple_transition(trip, new_status)

    # Đồng bộ thông tin tài xế sang chuyến
    if driver_info.name:
        trip.driver_name = driver_info.name
    if driver_info.phone:
        trip.phone_number = driver_info.phone
    if driver_info.license_plate:
        trip.license_plate = driver_info.license_plate
    trip.save()
    checkin.save()
    return trip


@transaction.atomic
def sign_stop_epod(*, trip, user, stop_id, signature, ext="png"):
    """
    Điều phối ký ePOD cho một điểm giao.
    `signature` là bytes ảnh chữ ký (web: từ decode_image_data_url, API: từ file upload).
    """
    try:
        stop = DeliveryStop.objects.get(id=stop_id, trip=trip)
    except (DeliveryStop.DoesNotExist, ValueError, TypeError):
        raise TripServiceError("Không tìm thấy điểm giao.")

    if stop.sequence != trip.current_delivery or trip.status != "delivered":
        raise TripServiceError("Chưa đến lượt ký kho này.")
    if not signature:
        raise TripServiceError("Chưa có chữ ký.")
    stop.coordinator_signature = ContentFile(signature, name=f"sig_{trip.id}_{stop.id}.{ext}")
    stop.coordinator_name = getattr(user, "full_name", None) or user.username
    stop.coordinator_signed_at = timezone.now()
    stop.save()

    generate_epod_pdf_for_stop(trip, stop)

    TripHistory.objects.create(
        trip=trip, status_trip=f"Điều phối đã ký ePOD {stop.name} lúc {now_text()}")
    return stop

@transaction.atomic
def report_delay(*, trip, user, reason):
    """Báo sự cố / delay: chuyển chuyến sang 'exception' và báo bộ phận điều phối."""
    trip.status = "exception"
    trip.save()

    checkin = DriverCheckin.objects.filter(trip=trip).last()
    if checkin:
        checkin.is_delayed = True
        checkin.delay_reason = reason
        checkin.save()
        # on_commit: chỉ gửi thông báo khi dữ liệu đã lưu thành công
        transaction.on_commit(lambda: notify_dispatch_team(
            trip, checkin.driver_name, checkin.phone_number, checkin.id_name, reason))
    return trip
