"""
views.py
---------
Nhận request, gọi services.py để xử lý, trả kết quả (JSON hoặc HTML).
"""

import json
import base64
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib import messages
from . import services
from .models import DeliveryStop, Order, Trip
from drivers.models import DriverCheckin
from .Astar import find_route_multi,find_route

# ============================================================
# PHẦN QUẢN LÝ (Manager / Dispatcher) 
# ============================================================
def stage_index(stages, status):
    keys = [s[0].lower() for s in stages]
    status = (status or "").lower()
    return keys.index(status) if status in keys else -1

@login_required
def manager_order_list(request):
    """Trang danh sách đơn hàng - (bảng theo dõi vận chuyển)."""
    # Nếu là Tài xế cố tình vào trang quản lý -> Chuyển về cổng Tài xế
    if request.user.is_driver():
        return redirect('driver_home')
    orders = services.list_orders()
    total = orders.count()
    completed = orders.filter(status="completed").count()
    failed = orders.filter(status__in=["exception", "cancelled"]).count()

    status_filter = request.GET.get("status")
    if status_filter:
        orders = orders.filter(status=status_filter)

    return render(request, "orders/manager_list.html", {
        "orders": orders,
        "total": total,
        "completed": completed,
        "failed": failed,
        "current_filter": status_filter or "all",
    })

@login_required
def manager_create_order(request):
    """Trang tạo đơn hàng mới cho Quản lý."""
    if request.user.is_driver():
        return redirect('driver_home')

    if request.method == "POST":
        order_code = request.POST.get('order_code', '').strip()
        pickup_address = request.POST.get('pickup_address', '').strip()
        delivery_address = request.POST.get('delivery_address', '').strip()

        if not order_code:
            return render(request, "orders/manager_create.html", {"error": "Vui lòng nhập mã đơn hàng!", "quantity_range": range(1,101)})

        try:
            pickup_coordinates = services.address_to_coordinates(pickup_address, locationiq_key="pk.56bb2de8696cadc027b049b2687a5f3d")
            delivery_coordinates = services.address_to_coordinates(delivery_address, locationiq_key="pk.56bb2de8696cadc027b049b2687a5f3d")
        except services.GeocodingError as e:
            return render(request, "orders/manager_create.html", {"error": str(e), "quantity_range": range(1,101)})

        try:
            order = services.create_order(
                order_code=order_code,
                product_name=request.POST.get('product_name', ''),
                sender_name=request.POST.get('sender_name', ''),
                receiver_name= request.POST.get('receiver_name', ''),
                receiver_phone=request.POST.get('receiver_phone', ''),
                pallet_qlt=request.POST.get('pallet_qlt', ''),
                dimensions=request.POST.get('dimensions', ''),
                weight=request.POST.get('weight') or None,
                pickup_address=pickup_address,
                pickup_coordinates=pickup_coordinates,
                delivery_address=delivery_address,
                delivery_coordinates=delivery_coordinates,
                pickup_time=request.POST.get('pickup_time') or None,
                delivery_time=request.POST.get('delivery_time') or None,
                status='available',
            )
            return redirect("manager_order_detail", order_code=order.order_code)
        except services.DuplicateOrderCodeError as e:
            return render(request, "orders/manager_create.html",{"error": str(e), "quantity_range": range(1,101)})

    return render(request, "orders/manager_create.html", {"quantity_range": range(1,101)})

@login_required
def manager_order_detail(request, order_code):
    """Trang chi tiết 1 đơn hàng."""
    if request.user.is_driver():
        return redirect('driver_home')
    try:
        order = services.get_order_by_code(order_code)
    except services.OrderNotFoundError:
        return render(request, "orders/manager_detail.html", {"not_found": True, "order_code": order_code})

    stages = [item[0].lower() for item in Order.Trang_Thai]
    current_status = (order.status or '').lower()
    current_index = stages.index(current_status) if current_status in stages else -1
    # Chỉ lấy bản ghi Check-in từ người dùng có role là Tài xế (DRIVER)
    '''last_checkin = (
    DriverCheckin.objects.filter(order=order, user__role='DRIVER')
    .exclude(seal_number__isnull=True, seal_number='')
    .last() 
    or DriverCheckin.objects.filter(order=order, user__role='DRIVER').last()
    or DriverCheckin.objects.filter(order=order).exclude(seal_number='', cargo_image__isnull=True).last()
    or DriverCheckin.objects.filter(order=order).last()
)
    if request.method == "POST":
        action = request.POST.get('action')
        sig_data = request.POST.get('coordinator_signature_data')
        if sig_data and ';base64,' in sig_data:
            if not last_checkin:
                last_checkin = DriverCheckin.objects.create(order=order)
            if request.user.is_authenticated:
                last_checkin.coordinator_name = request.user.get_full_name() or request.user.username
            else:
                last_checkin.coordinator_name ="Điều phối viên"
            last_checkin.coordinator_signed_at = timezone.now()
            format, imgstr = sig_data.split(';base64,')
            ext = format.split('/')[-1]
            file_name = f"coord_sig_{order.id}_{int(timezone.now().timestamp())}.{ext}"
            last_checkin.coordinator_signature.save(file_name, ContentFile(base64.b64decode(imgstr)),save=True)
            order.status = 'completed' 
            order.save()
            return redirect('manager_order_detail', order_code=order_code)'''
    # Xử lý an toàn route để tránh KeyError
    route_path = []
    route_distance = None
    try: 
        if order.pickup_latitude is not None and order.pickup_longitude is not None and order.delivery_latitude is not None and order.delivery_longitude is not None:
            route = find_route(
                order.pickup_latitude,
                order.pickup_longitude,
                order.delivery_latitude,
                order.delivery_longitude
            )
            if isinstance(route, dict):
                route_path = route.get("path", [])
                route_distance = route.get("distance", None)
            elif isinstance(route, (list, tuple)) and len(route) >= 2:
                route_path = route[0]
                route_distance = route[1]
    except Exception:
        route_path = []
        route_distance = None
    '''try: 
        if order.pickup_latitude is not None and order.pickup_longitude is not None and order.delivery_latitude is not None and order.delivery_longitude is not None:
            route = find_route(
                order.pickup_latitude,
                order.pickup_longitude,
                order.delivery_latitude,
                order.delivery_longitude
            )   
    except:
        route = None'''

    return render(request, "orders/manager_detail.html", {
        "order": order,
        "stages": Order.Trang_Thai, 
        "current_index": current_index,
        "not_found": False,
        """"last_checkin": last_checkin,"""
        "route": route_path,
        "route_distance": route_distance,
        "is_driver": False,
    })

@login_required
def claim_order(request):
    """View xử lý khi Tài xế bấm ĐĂNG KÝ NHẬN ĐƠN"""
    if request.method == 'POST':
        order_id = request.POST.get('order_id')
        order = Order.objects.filter(id=order_id).first()
        
        if order:
            user = request.user
            
            # Ưu tiên lấy Tên từ: Form submit -> full_name -> first_name/last_name -> default 'Chưa cập nhật tên'
            driver_name_val = (
                request.POST.get('driver_name', '').strip() or 
                getattr(user, 'full_name', '').strip() or 
                user.get_full_name().strip() or 
                "Tài xế"
            )

            # Lấy số điện thoại tài xế (nếu không có trường phone thì lấy username)
            phone_val = (
                request.POST.get('phone_number', '').strip() or 
                getattr(user, 'phone', '').strip() or 
                user.username
            )

            # 1. Chuyển trạng thái đơn hàng
            if order.status == 'available':
                order.status = 'confirmed'
                order.save()

            # 3. Điều hướng
            if user.is_driver():
                return redirect('driver_home')
            return redirect('manager_order_detail', order_code=order.order_code)
            
    return redirect('driver_home' if request.user.is_driver() else 'manager_order_list')

def reject_order(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    if order.status == 'available':
        order.driver = None  # Gỡ tài xế ra khỏi đơn để đơn có thể quay lại trạng thái tìm tài xế khác nếu cần
        order.save()
        DriverCheckin.objects.filter(order=order).delete()
    return redirect('manager_order_list')

@login_required
@require_POST
def manager_delete_order(request, order_code):
    """
    View xử lý xóa đơn hàng dành riêng cho Điều phối/Admin.
    """
    if request.user.is_driver():
        return redirect('driver_home')

    try:
        services.delete_order(order_code)
    except services.OrderNotFoundError:
        pass  # Đơn hàng không tồn tại hoặc đã bị xóa trước đó

    return redirect('manager_order_list')

@login_required
def manager_trip_list(request):
    """Trang danh sách chuyến đi - (bảng theo dõi vận chuyển)."""
    if request.user.is_driver():
        return redirect('driver_home')
    trips = services.list_trips()
    total = trips.count()
    completed = trips.filter(status="completed").count()
    failed = trips.filter(status__in=["exception", "cancelled"]).count()

    status_filter = request.GET.get("status")
    if status_filter:
        trips = trips.filter(status=status_filter)

    return render(request, "orders/manager_list_trip.html", {
        "trips": trips,
        "total": total,
        "completed": completed,
        "failed": failed,
        "current_filter": status_filter or "all",
    })

@login_required
def manager_create_trip(request):
    """Trang tạo chuyến đi mới cho Quản lý."""
    if request.user.is_driver():
        return redirect('driver_home')
    
    available_orders = Order.objects.filter(trip__isnull=True, status__in=['available'])
    if request.method == "POST":
        try:
            trip = services.create_trip_from_orders(
                trip_code=request.POST.get("trip_code", "").strip(),
                order_ids=request.POST.getlist("order_ids"),
            )
        except services.OrderServiceError as e:
            return render(request, "orders/manager_create_trip.html", { "error": str(e)})
        return redirect("manager_trip_detail", trip_code=trip.trip_code)

    return render(request, "orders/manager_create_trip.html", {"available_orders": available_orders})

@login_required
def manager_trip_detail(request, trip_code):
    """Trang chi tiết 1 chuyến đi."""
    if request.user.is_driver():
        return redirect('driver_home')
    try:
        trip = services.get_trip_by_code(trip_code)
    except services.OrderNotFoundError:
        return render(request, "orders/manager_detail_trip.html", {"not_found": True, "trip_code": trip_code})
    if request.method == "POST":
        return handle_trip_post(request, trip)

    context = {
        "trip": trip,
        "orders": trip.orders.order_by("id"),
        "stages": Trip.Trang_Thai,
        "current_index": stage_index(Trip.Trang_Thai, trip.status),
        "not_found": False,
        "last_checkin": services.get_last_checkin(trip),
        "histories": trip.histories.all(),
    }
    context.update(services.delivery_context(trip))
    return render(request, "orders/manager_detail_trip.html", context)
def handle_trip_post(request, trip):
    """Mỗi form trên trang chi tiết chuyến gửi kèm 1 hidden input name="action"."""
    action = request.POST.get("action")

    if action == "sign_stop_epod":
        try:
            stop = services.sign_stop_epod(
                request.user, trip,
                stop_id=request.POST.get("stop_id"),
                sig_data=request.POST.get("coordinator_signature_data"),
            )
        except services.OrderServiceError as e:
            messages.error(request, str(e))
        else:
            render(request, "orders/manager_detail_trip.html", {"trip": trip, "message": f"Đã ký ePOD {stop.name}."})

    return redirect("manager_trip_detail", trip_code=trip.trip_code)

@login_required
def claim_trip(request):
    """View xử lý khi Tài xế bấm ĐĂNG KÝ NHẬN CHUYẾN XE"""
    if request.method == 'POST':
        trip_id = request.POST.get('trip_id')
        trip = Trip.objects.filter(id=trip_id).first()
        
        if trip:
            user = request.user
            
            # Ưu tiên lấy Tên từ: Form submit -> full_name -> first_name/last_name -> default 'Chưa cập nhật tên'
            driver_name_val = (
                request.POST.get('driver_name', '').strip() or 
                getattr(user, 'full_name', '').strip() or 
                user.get_full_name().strip() or 
                "Tài xế"
            )

            # Lấy số điện thoại tài xế (nếu không có trường phone thì lấy username)
            phone_val = (
                request.POST.get('phone_number', '').strip() or 
                getattr(user, 'phone', '').strip() or 
                user.username
            )

            # 1. Chuyển trạng thái chuyến đi
            if trip.status == 'waiting':
                trip.status = 'picking'
                trip.driver = request.user
                trip.save()

            # 3. Điều hướng
            if user.is_driver():
                return redirect('driver_home')
            return redirect('manager_trip_detail', trip_code=trip.trip_code)
            
    return redirect('driver_home' if request.user.is_driver() else 'manager_trip_list')

@login_required
def claim_trip(request):
    """View xử lý khi Tài xế bấm ĐĂNG KÝ NHẬN CHUYẾN XE"""
    if request.method == 'POST':
        trip_id = request.POST.get('trip_id')
        trip = Trip.objects.filter(id=trip_id).first()
        
        if trip:
            user = request.user
            
            # Ưu tiên lấy Tên từ: Form submit -> full_name -> first_name/last_name -> default 'Chưa cập nhật tên'
            driver_name_val = (
                request.POST.get('driver_name', '').strip() or 
                getattr(user, 'full_name', '').strip() or 
                user.get_full_name().strip() or 
                "Tài xế"
            )

            # Lấy số điện thoại tài xế (nếu không có trường phone thì lấy username)
            phone_val = (
                request.POST.get('phone_number', '').strip() or 
                getattr(user, 'phone', '').strip() or 
                user.username
            )

            # 1. Chuyển trạng thái chuyến đi
            if trip.status == 'waiting':
                trip.status = 'picking'
                trip.driver = request.user
                trip.save()

            # 3. Điều hướng
            if user.is_driver():
                return redirect('driver_home')
            return redirect('manager_trip_detail', trip_code=trip.trip_code)
            
    return redirect('driver_home' if request.user.is_driver() else 'manager_trip_list')

@login_required
@require_POST
def manager_delete_trip(request, trip_code):
    """
    View xử lý xóa đơn hàng dành riêng cho Điều phối/Admin.
    """
    if request.user.is_driver():
        return redirect('driver_home')

    try:
        services.delete_trip(trip_code)
    except services.OrderNotFoundError:
        pass  # Chuyến đi không tồn tại hoặc đã bị xóa trước đó
    return redirect('manager_trip_list')

def reject_trip(request, trip_id):
    trip = get_object_or_404(Trip, id=trip_id)
    if trip.status in ['waiting']:
        trip.status = 'waiting'
        trip.save()
        DriverCheckin.objects.filter(trip=trip).delete()
    return redirect('manager_trip_list')

'''def history_trip(request, trip_code):
    trip = get_object_or_404(Trip, trip_code= trip_code)
    if request.method == "POST":
        action = request.POST.get('action')
        TripHistory.objects.create(
            trip=trip,
            status_trip=f"Đã cập nhật lúc {timezone.now().strftime('%H:%M - %d/%m/%Y')}"
        )
        
        trip.save()
        return redirect('history_trip', trip_code=trip.trip_code) 
    histories = trip.triptrip_history.all().order_by('-id') 
    context = {
        'trip': trip,
        'histories': histories,
    }
    return render(request, 'drivers/history_trip.html', context)'''
