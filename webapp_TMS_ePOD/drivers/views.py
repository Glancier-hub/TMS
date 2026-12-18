import base64
from django.utils import timezone
from django.core.files.base import ContentFile
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from orders.models import Order,Trip, TripHistory, DeliveryStop
from .services import TripServiceError
from . import services
from orders.services import (build_pickups,build_deliveries, pickup_context, advance_pickup,PICKUP_NEXT,delivery_context,advance_delivery,DELIVERY_NEXT, InvalidStatusTransitionError)
from collections import defaultdict
def notify_dispatch_team(trip, driver_name, phone, id, reason):
    print(f"[Cảnh báo giao hàng trễ] Chuyến #{trip.trip_code} bị hoãn")
    print(f" Tài xế: {driver_name} ({phone}) - Lý do: {reason}")

# VIEW 1: Chỉ hiển thị danh sách công việc
def driver_home(request):
    # 1. Chỉ chứa các đơn mới hoàn toàn, chờ tài xế bấm nhận
    available_trips = Trip.objects.filter(status__in=['waiting', 'Đang chờ']).order_by('-id')
    # 2. Các đơn đã được điều phối xác nhận hoặc đang chạy 
    my_active_trips = Trip.objects.filter(
        status__in=[
            'waiting', 'Đang chờ',
            'picking', 'Xe đang đi lấy hàng',
            'at_OEM', 'Xe đã đến nhà máy',     
            'wait_for_picking', 'Xe đang lấy hàng',
            'leaving_OEM', 'Xe rời khỏi nhà máy',
            'in_transit', 'Xe đang giao hàng',
            'arrived', 'Xe vào điểm giao',
            'delivered', 'Xe giao hàng xong',
        ],
        driver_checkins__driver_name = request.user.full_name
    ).order_by('-id')
    my_completed_trips = Trip.objects.filter(driver_checkins__driver_name = request.user.full_name, status__in=['completed', 'Xe đã ký bàn giao']).order_by('-id')
    context = {
        'available_trips': available_trips,
        'my_active_trips': my_active_trips,
        'my_completed_trips': my_completed_trips,
        'user': request.user,
    }
    return render(request, 'drivers/driver.html', context)

# VIEW 2: Trang chi tiết xử lý độc lập cho MỘT đơn hàng
POST_ACTIONS = {"accept_trip", "update_status", "sign_stop_epod", "trigger_delay"}


def driver_trip_detail(request, trip_id):
    trip = get_object_or_404(Trip, id=trip_id)

    if request.method == "POST":
        action = request.POST.get("action")
        if action in POST_ACTIONS:
            _handle_post(request, trip, action)
            return redirect("driver_trip_detail", trip_id=trip.id)

    return render(request, "drivers/driver_order_detail.html",
                  _build_context(request.user, trip))


def _handle_post(request, trip, action):
    """Đọc dữ liệu từ form, gọi service tương ứng, đổi kết quả/lỗi thành messages."""
    user, post = request.user, request.POST

    info = services.build_driver_info(
        user, trip,
        driver_name=post.get("driver_name", "").strip(),
        phone_number=post.get("phone_number", ""),
        id_name=post.get("id_name", ""),
        license_plate=post.get("license_plate", "").strip(),
    )

    try:
        if action == "accept_trip":
            services.accept_trip(trip=trip, user=user, driver_info=info)
            messages.success(request, "Đã gửi thông tin về điều phối!")

        elif action == "update_status":
            services.update_trip_status(
                trip=trip, user=user, driver_info=info,
                new_status=post.get("status") or "",
                seal_number=(post.get("seal_number") or "").strip(),
                cargo_image=request.FILES.get("cargo_image"),
            )
            messages.success(
                request,
                f"Đã lưu và đồng bộ thông tin đơn #{trip.trip_code} "
                f"thành công lúc {services.now_text()}")

        elif action == "sign_stop_epod":
            signature, ext = services.decode_image_data_url(
                post.get("coordinator_signature_data"))
            stop = services.sign_stop_epod(
                trip=trip, user=user, stop_id=post.get("stop_id"),
                signature=signature, ext=ext)
            messages.success(request, f"Đã ký ePOD {stop.name}.")

        elif action == "trigger_delay":
            services.report_delay(
                trip=trip, user=user, reason=post.get("delay_reason_input"))
            messages.warning(
                request,
                f"Đã gửi cảnh báo sự cố về bộ phận điều phối! "
                f"Đơn hàng #{trip.trip_code} gặp sự cố lúc {services.now_text()}")

    except (TripServiceError, InvalidStatusTransitionError) as e:
        messages.error(request, str(e))


def _build_context(user, trip):
    orders = services.order_by_trip(trip)
    context = {
        "trip": trip,
        "last_checkin": services.get_last_checkin(trip),
        "user": user,
        "saved_plate": services.get_saved_plate(user),
        "is_driver": True,
        "select_order": orders,
        "warehouse_groups": services.group_orders_by_address(orders).items(),
    }
    context.update(pickup_context(trip))
    context.update(delivery_context(trip))
    return context
