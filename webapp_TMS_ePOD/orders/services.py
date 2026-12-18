"""
services.py
------------
Business logic - state machine kiểm soát việc đổi trạng thái đơn hàng.
"""

import base64
import binascii
from pathlib import Path
from tolead1 import settings
from django.core.files.base import ContentFile
from drivers.models import DriverCheckin
from .Astar import find_route_multi, find_route
from .models import Order,Trip, TripHistory, PickupStop, DeliveryStop
from django.db import transaction
import requests
from django.utils import timezone
from io import BytesIO
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
from django.template.loader import render_to_string
from xhtml2pdf import pisa

class OrderServiceError(Exception):
    """lỗi nghiệp vụ, view sẽ hiển thị message cho người dùng."""

class OrderNotFoundError(Exception):
    pass

class InvalidStatusTransitionError(Exception):
    pass

class DuplicateOrderCodeError(Exception):
    pass

class GeocodingError(Exception):
    pass

class TripValidationError(OrderServiceError):
    pass

class TripNOtFoundError(OrderNotFoundError):
    pass
# State machine: từ trạng thái hiện tại, được phép đi tới những trạng thái nào
ALLOWED_TRANSITIONS = {
    "pending": ["confirmed", "cancelled"],
    "confirmed": ["at_OEM", "cancelled"],
    "at_OEM":["in_transit","cancelled"],
    "in_transit": ["delivered", "exception"],
    "exception": ["in_transit", "cancelled"],
    "delivered": [],
    "cancelled": [],
}

# Với mỗi trạng thái hiện tại, xác định bước KẾ TIẾP trên tuyến chính
# (dùng cho nút "xác nhận theo từng giai đoạn" của tài xế)
NEXT_STAGE = {
    "pending": "confirmed",
    "confirmed": "at_OEM",
    "at_OEM": "in_transit",
    "in_transit": "delivered",
}

MAX_TRIP_WEIGHT = 2000 
FAILED_STATUS = ["exception", "cancelled"]
DEPOT = {"name": "Điểm đầu","type": "start", "lat": 20.9490439, "lng": 105.7685941}

def _norm(addr):
    return " ".join((addr or "").lower().split())

def get_available_orders():
    return Order.objects.filter(trip__isnull=True, status ="available")

def get_last_checkin(trip):
    return DriverCheckin.objects.filter(trip=trip).last()

#ĐƠN HÀNG
def get_order_by_code(order_code: str) -> Order:
    try:
        return Order.objects.get(order_code=order_code)
    except Order.DoesNotExist:
        raise OrderNotFoundError(f"Không tìm thấy đơn hàng có mã '{order_code}'.")

def list_orders():
    return Order.objects.all()  # Meta.ordering đã quy định sắp xếp mới nhất trước

def create_order(
    order_code,
    sender_name="",
    receiver_name="",
    receiver_phone="",
    receiver_address="",
    product_name="",
    dimensions="",
    weight=None,
    pickup_address="",
    pickup_coordinates=(None, None),
    delivery_address="",
    delivery_coordinates=(None, None),
    pickup_time=None,
    delivery_time=None,
    status="available",
    **kwargs
):
    """
    Kiểm tra đơn hàng có trùng lặp không?
    """
    if Order.objects.filter(order_code=order_code).exists():
        raise DuplicateOrderCodeError(f"Đơn hàng với mã '{order_code}' đã tồn tại.")

    return Order.objects.create(
        order_code=order_code,
        sender_name=sender_name or "",
        receiver_name=receiver_name or "",
        receiver_phone=receiver_phone or "",
        receiver_address=receiver_address or "",
        product_name=product_name or "",
        dimensions=dimensions or "",
        weight=weight,
        pickup_address=pickup_address or "",
        pickup_latitude=pickup_coordinates[0],
        pickup_longitude=pickup_coordinates[1],
        delivery_address=delivery_address or "",
        delivery_latitude=delivery_coordinates[0],
        delivery_longitude=delivery_coordinates[1],
        pickup_time=pickup_time,
        delivery_time=delivery_time,
        status=status,
        **kwargs
    )

locationiq_key = "pk.56bb2de8696cadc027b049b2687a5f3d"

def address_to_coordinates(address, locationiq_key):
    if not address or not address.strip():
        raise GeocodingError("Địa chỉ đang trống, không thể xác định tọa độ.")

    url = "https://us1.locationiq.com/v1/search.php"
    params = {"key": locationiq_key, "q": address, "format": "json", "limit": 1}
    headers = {"User-Agent": "TMS-NCKH-DemoApp/1.0"}

    try:
        response = requests.get(url, params=params, headers=headers, timeout=15)
    except requests.exceptions.RequestException as e:
        raise GeocodingError(f"Không kết nối được dịch vụ định vị: {e}")

    if response.status_code != 200:
        raise GeocodingError(f"Dịch vụ định vị trả về lỗi (mã {response.status_code}).")

    data = response.json()
    if not data:
        raise GeocodingError(f"Không xác định được vị trí cho địa chỉ: '{address}'.")

    return float(data[0]["lat"]), float(data[0]["lon"])

def advance_order_status(order_code: str) -> Order:
    """
    Đưa đơn hàng tới TRẠNG THÁI KẾ TIẾP trên tuyến chính (dùng cho nút bấm của tài xế).
    Không cần truyền new_status - hàm tự tính bước kế tiếp hợp lệ.
    """
    order = get_order_by_code(order_code)
    next_status = NEXT_STAGE.get(order.status)

    if not next_status:
        raise InvalidStatusTransitionError(
            f"Đơn hàng đang ở trạng thái '{order.get_status_display()}', không còn bước kế tiếp để xác nhận."
        )

    order.status = next_status
    order.save()  # Django tự cập nhật lại "updated_at" (auto_now=True)
    return order
def delete_order(order_code: str) -> bool:
    """
    Xóa đơn hàng khỏi hệ thống theo mã order_code.
    """
    order = get_order_by_code(order_code)
    order.delete()
    return True

def get_order_route(order):
    """Trả về (route_path, route_distance); thiếu tọa độ hoặc lỗi thì ([], None)."""
    coords = (
        order.pickup_latitude, order.pickup_longitude,
        order.delivery_latitude, order.delivery_longitude,
    )
    if any(c is None for c in coords):
        return [], None
    try:
        route = find_route(*coords)
    except Exception:
        return [], None
    if isinstance(route, dict):
        return route.get("path", []), route.get("distance")
    if isinstance(route, (list, tuple)) and len(route) >= 2:
        return route[0], route[1]
    return [], None

#TRIP
def create_trip(
        trip_code, 
        status="waiting",
        weight_carrying = None, 
        picking_at=None, 
        final_destination = "",
        final_destination_coordinates=(None, None),
        **kwargs) -> Trip:
    """
    Tạo một chuyến đi mới.
    """
    if Trip.objects.filter(trip_code=trip_code).exists():
        raise DuplicateOrderCodeError(f"Chuyến đi với mã '{trip_code}' đã tồn tại.")
    return Trip.objects.create(
        trip_code=trip_code,
        status=status,
        weight_carrying=weight_carrying,
        picking_at=picking_at,
        final_destination=final_destination,
        final_destination_latitude=final_destination_coordinates[0],
        final_destination_longitude=final_destination_coordinates[1],
        **kwargs
     )

def create_trip_from_orders(trip_code, order_ids):
    """Validate, tính lộ trình rồi tạo chuyến từ các đơn 'available'."""
    if not trip_code:
        raise TripValidationError("Vui lòng nhập mã chuyến đi!")

    try:
        ids = {int(i) for i in order_ids}
    except (TypeError, ValueError):
        raise TripValidationError("Danh sách đơn hàng không hợp lệ!")
    if not ids:
        raise TripValidationError("Vui lòng chọn ít nhất một đơn hàng!")

    selected = list(
        get_available_orders().select_for_update().filter(id__in=ids).order_by("id")
    )
    if len(selected) != len(ids):
        raise TripValidationError(
            "Một số đơn hàng đã được gán cho chuyến đi khác hoặc không tồn tại!")

    total_weight = sum(o.weight or 0 for o in selected)
    if total_weight > MAX_TRIP_WEIGHT:
        raise TripValidationError(
            f"Tổng trọng lượng các đơn hàng vượt quá giới hạn {MAX_TRIP_WEIGHT} kg. "
            f"Vui lòng kiểm tra lại.")

    raw_stops = build_stops(selected)
    try:
        route, distance, deli_order = find_route_multi(raw_stops)
    except Exception as e:
        raise TripValidationError(f"Không tính được lộ trình: {e}")
    last_order = selected[-1]
    stop_text = " -> ".join(s["name"] for s in deli_order)
    trip = create_trip(
        trip_code=trip_code,
        status="waiting",
        weight_carrying=total_weight,
        final_destination=stop_text,
        final_destination_coordinates=(last_order.delivery_latitude, last_order.delivery_longitude),
        route={"stops": deli_order, "route": route, "distance": distance},
    )
    Order.objects.filter(id__in=[o.id for o in selected]).update(trip=trip)
    build_pickups(trip, deli_order)
    build_deliveries(trip, deli_order)
    return trip

def list_trips():
    return Trip.objects.all()  # Meta.ordering đã quy định sắp xếp mới nhất trước

def get_trip_by_code(trip_code: str) -> Trip:
    try:
        return Trip.objects.get(trip_code=trip_code)
    except Trip.DoesNotExist:
        raise OrderNotFoundError(f"Không tìm thấy chuyến đi có mã '{trip_code}'.")

def get_trip_by_id(trip_id) -> Trip:
    trip = Trip.objects.filter(id = trip_id).first()
    if trip is None:
        raise TripNOtFoundError
    return trip

def delete_trip(trip_code: str) -> bool:
    """
    Xóa chuyến đi khỏi hệ thống theo mã trip_code.
    """
    trip = get_trip_by_code(trip_code)
    trip.delete()
    return True
# ===================== NHIỀU ĐIỂM LẤY HÀNG =====================
# 3 bước tại nhà máy, lặp lại cho từng điểm lấy
PICKUP_NEXT = {
    "at_OEM": "wait_for_picking",
    "wait_for_picking": "leaving_OEM",
    "leaving_OEM": "in_transit",
}

def build_pickups(trip, data):
    """Gộp các đơn cùng địa chỉ lấy thành 1 điểm lấy."""
    if trip.pickups.exists():
        return
    groups = {}

    for o in trip.orders.order_by("id"):
        addr = _norm(o.pickup_address)
        if addr:
            groups.setdefault(addr, []).append(o)

    pickup_seq = 0
    for pop,s in enumerate(data, start =1):
        if s["type"] != "pickups":
            continue
        pickup = groups.pop(_norm(s["name"]),None)
        if not pickup:
            continue
        pickup_seq += 1
        p = PickupStop.objects.create(
            trip=trip, sequence=pickup_seq, name=pickup[0].pickup_address.strip(),
            latitude=pickup[0].pickup_latitude, longitude=pickup[0].pickup_longitude,
        )
        p.orders.set(pickup)


def pickup_context(trip):
    total = trip.pickups.count()
    cur = trip.pickups.filter(sequence=trip.current_pickup).first()
    return {
        "pickup_total": total,
        "pickup_no": trip.current_pickup,
        "pickup_next_no": trip.current_pickup + 1,
        "current_pickup": cur,
        "done_pickups": trip.pickups.exclude(done_at=None),
    }
DELIVERY_NEXT = {
    "in_transit": "arrived",
    "arrived": "delivered",
    "delivered": "completed",
}
def build_deliveries(trip,data):
    """Gộp các đơn cùng địa chỉ lấy thành 1 điểm giao."""
    if trip.deliveries.exists():
        return
    groups = {}
    for o in trip.orders.order_by("id"):
        addr = _norm(o.delivery_address)
        if addr:
            groups.setdefault(addr, []).append(o)
    delivery_seq = 0
    for pop,s in enumerate(data, start =1):
        if s["type"] != "deliveries":
            continue
        delivery = groups.pop(_norm(s["name"]),None)
        if not delivery:
            continue
        delivery_seq += 1
        p = DeliveryStop.objects.create(
                trip=trip, sequence=delivery_seq, name=delivery[0].pickup_address.strip(),
                latitude=delivery[0].pickup_latitude, longitude=delivery[0].pickup_longitude,
            )
        p.orders.set(delivery)

def delivery_context(trip):
    total = trip.deliveries.count()
    cur = trip.deliveries.filter(sequence = trip.current_delivery).first()
    return {

        "delivery_total": total,
        "delivery_no": trip.current_delivery,
        "delivery_next_no": trip.current_delivery + 1,
        "current_delivery": cur,
        "done_deliveries": trip.deliveries.exclude(done_at=None),
    }

def watermark_cargo_image(image_file, driver_name, license_plate, seal_code):
    """In đè thời gian thực, họ tên tài xế, biển số xe và mã seal lên góc dưới ảnh."""
    img = Image.open(image_file).convert("RGB")
    draw = ImageDraw.Draw(img)
    w, h = img.size

    font_size = max(16, int(w * 0.025))
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except IOError:
        font = ImageFont.load_default()

    now_str = timezone.localtime().strftime("%d/%m/%Y %H:%M:%S")
    text = (
        f"Thời gian: {now_str}\n"
        f"Tài xế: {driver_name} | Biển số: {license_plate}\n"
        f"Mã Seal: {seal_code or 'Chưa niêm phong'}"
    )

    padding = 12
    bbox = draw.multiline_textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    draw.rectangle([10, h - th - padding * 2 - 10, 10 + tw + padding * 2, h - 10], fill=(0, 0, 0))
    draw.multiline_text((10 + padding, h - th - padding - 10), text, fill=(255, 255, 0), font=font)

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    img.close()
    return ContentFile(buf.getvalue(), name=getattr(image_file, "name", "cargo.jpg"))


def generate_epod_pdf_for_stop(trip, delivery_stop):
    """Kết xuất biên bản ePOD chuẩn hóa thành tệp PDF lưu vào thư mục chuyến đi."""
    pickup_stops = trip.pickups.all().order_by("sequence")
    checkin = get_last_checkin(trip)
    font_dir = Path(settings.BASE_DIR) /"static"/"fonts"
    regular = font_dir /"BeVietNamPro-Regular.ttf"
    bold = font_dir /"BeVietNamPro-Bold.ttf"
    html_string = render_to_string("orders/ePOD_pdf_document.html", {
        "trip": trip,
        "delivery_stop": delivery_stop,
        "pickup_stops": pickup_stops,
        "checkin": checkin,
        "font_regular": regular,
        "font_bold": bold,
    })

    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(
        BytesIO(html_string.encode("utf-8")),
        dest=pdf_buffer,
        encoding="utf-8"
    )
    if not pisa_status.err:
        filename = f"ePOD_{trip.trip_code}_Kho{delivery_stop.sequence}.pdf"
        delivery_stop.epod_pdf.save(filename, ContentFile(pdf_buffer.getvalue()), save=True)

@transaction.atomic
def advance_pickup(trip, new_status, seal_number="", cargo_image=None):
    """Xử lý 3 bước ở nhà máy cho điểm lấy hiện tại.
    Trả về (trạng thái chuyến mới, nội dung thông báo cho điều phối)."""
    if PICKUP_NEXT.get(trip.status) != new_status:
        raise InvalidStatusTransitionError("Sai thứ tự bước, vui lòng tải lại trang.")

    p = trip.pickups.select_for_update().filter(sequence=trip.current_pickup).first()
    if p is None:
        raise InvalidStatusTransitionError("Không tìm thấy điểm lấy hiện tại.")

    total = trip.pickups.count()
    now = timezone.now()
    t = timezone.localtime(now).strftime("%H:%M %d/%m/%Y")
    tag = f"điểm lấy {p.sequence}/{total} ({p.name})"

    if new_status == "wait_for_picking":          # bấm "đã đến"
        p.arrived_at = now
        trip.wait_for_picking_at = now
        notice = f"Xe đã đến {tag} lúc {t}"
    elif new_status == "leaving_OEM":             # bấm "đang lấy hàng"
        p.picking_at = now
        trip.leaving_OEM_at = now
        notice = f"Xe đang lấy hàng tại {tag} lúc {t}"
    else:                                         # bấm "lấy xong"
        if not (cargo_image or p.cargo_image):
            raise InvalidStatusTransitionError("Cần chụp ảnh lô hàng của điểm này.")
        p.done_at = now    
                         
        if cargo_image:
            p.cargo_image = cargo_image

        p.orders.update(status="at_OEM")

        if p.sequence < total:
            # Chưa đến điểm cuối: chuyển sang điểm lấy tiếp theo, ảnh gốc đã được lưu tạm
            trip.current_pickup = p.sequence + 1
            new_status = "at_OEM"
            notice = f"Lấy xong {tag}, chuyển sang điểm lấy {p.sequence + 1}/{total} lúc {t}"
        else:
            # Đã đến điểm lấy cuối cùng: bắt buộc nhập mã Seal tổng của cả chuyến
            if not seal_number:
                raise InvalidStatusTransitionError("Cần nhập số seal của chuyến.")
            trip.seal_number = seal_number
            trip.in_transit_at = now
            p.save()  # Ghi file ảnh của điểm cuối xuống ổ cứng trước khi chạy vòng lặp đóng dấu

            # lên tất cả các ảnh của mọi điểm lấy trong chuyến (Điểm 1, Điểm 2, Điểm 3...)
            checkin = get_last_checkin(trip)
            driver_name = checkin.driver_name if checkin else (trip.driver.full_name if trip.driver else "Tài xế")
            license_plate = checkin.license_plate if checkin else "N/A"

            for stop_item in trip.pickups.all():
                if stop_item.cargo_image:
                    watermarked = watermark_cargo_image(
                        stop_item.cargo_image.path,
                        driver_name,
                        license_plate,
                        seal_number
                    )
                    # Ghi đè ảnh đã đóng dấu trực tiếp vào file ảnh cũ của từng điểm
                    with open(stop_item.cargo_image.path, "wb") as f:
                        f.write(watermarked.read())

            notice = f"Lấy xong {tag}, niêm phong seal {seal_number}, xe rời nhà máy lúc {t}"

    p.save()
    trip.status = new_status
    trip.save()
    TripHistory.objects.create(trip=trip, status_trip=notice)
    return new_status, notice

@transaction.atomic
def advance_delivery(trip, new_status):
    if DELIVERY_NEXT.get(trip.status) != new_status:
        raise InvalidStatusTransitionError("Sai thứ tự bước, vui lòng tải lại trang.")
    d = trip.deliveries.select_for_update().filter(sequence=trip.current_delivery).first()
    if d is None:
        raise InvalidStatusTransitionError("Không tìm thấy điểm giao hiện tại.")

    total = trip.deliveries.count()
    now = timezone.now()
    t = timezone.localtime(now).strftime("%H:%M %d/%m/%Y")
    tag = f"điểm giao {d.sequence}/{total} ({d.name})"
    print(total, d.sequence, trip.current_delivery)

    if new_status == "arrived":                   # bấm "vào điểm giao"
        d.logging_at = now
        trip.arrived_at = now
        notice = f"Xe đã vào {tag} lúc {t}"
    elif new_status == "delivered":               # bấm "bắt đầu giao"
        d.delivering_at = now
        trip.delivered_at = now
        notice = f"Xe đang giao hàng tại {tag} lúc {t}"
    else:                                         # bấm "giao xong"
        if not d.coordinator_signed_at:
            raise InvalidStatusTransitionError(
                f"Điều phối chưa ký ePOD {d.name}. Vui lòng chờ ký xong.")
        d.done_at = now
        d.orders.update(status="completed")
        if d.sequence < total:                   
            trip.current_delivery = d.sequence + 1
            new_status = "in_transit"
            notice = f"Giao xong {tag}, chuyển sang điểm giao {d.sequence + 1}/{total} lúc {t}"
        else:                                     
            trip.completed_at = now
            notice = f"Giao xong {tag}, hoàn tất chuyến lúc {t}"

    d.save()
    trip.status = new_status                    
    trip.save()
    TripHistory.objects.create(trip=trip, status_trip=notice)
    return new_status, notice

def build_stops(orders):
    stops = [dict(DEPOT)]
    seen = set()

    def add(name, type, lat, lng):
        if lat is None or lng is None:
            return
        key = (round(float(lat), 6), round(float(lng), 6))
        if key in seen:
            return
        seen.add(key)
        stops.append({"name": (name or "").strip(), "type": type, "lat": float(lat), "lng": float(lng)})

    for o in orders:
        add(o.pickup_address, "pickups", o.pickup_latitude, o.pickup_longitude)
    for o in orders:
        add(o.delivery_address, "deliveries", o.delivery_latitude, o.delivery_longitude)
    return stops

def decode_signature(sig_data, filename_prefix):
    """Chuỗi data URL base64 -> ContentFile; sai định dạng thì trả None."""
    if not sig_data or "data:image" not in sig_data or ";base64," not in sig_data:
        return None
    header, imgstr = sig_data.split(";base64,", 1)
    ext = header.split("/")[-1]
    try:
        raw = base64.b64decode(imgstr)
    except (binascii.Error, ValueError):
        return None
    return ContentFile(raw, name=f"{filename_prefix}.{ext}")

def _fmt_time(dt):
    return timezone.localtime(dt).strftime("%H:%M %d/%m/%Y")
@transaction.atomic
def sign_stop_epod(user, trip, stop_id, sig_data):
    """Lưu chữ ký điều phối cho điểm giao hiện tại (chuyến phải đang ở bước 'delivered')."""
    stop = DeliveryStop.objects.select_for_update().filter(id=stop_id, trip=trip).first()
    if stop is None:
        raise OrderNotFoundError("Không tìm thấy điểm giao.")
    if stop.sequence != trip.current_delivery or trip.status != "delivered":
        raise InvalidStatusTransitionError("Chưa đến lượt ký kho này.")

    signature = decode_signature(sig_data, f"sig_{trip.id}_{stop.id}")
    if signature is None:
        raise TripValidationError("Chưa có chữ ký hoặc chữ ký không hợp lệ.")

    now = timezone.now()
    stop.coordinator_signature = signature
    stop.coordinator_name = getattr(user, "full_name", "") or user.username
    stop.coordinator_signed_at = now
    stop.save()

    generate_epod_pdf_for_stop(trip, stop)

    TripHistory.objects.create(
        trip=trip,
        status_trip=f"Điều phối đã ký ePOD {stop.name} lúc {_fmt_time(now)}",
    )
    return stop