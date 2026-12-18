from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import User

def role_selection_view(request):
    """Nếu đã đăng nhập từ trước, tự động chuyển hướng đúng trang làm việc"""
    if request.user.is_authenticated:
        if request.user.is_superuser or getattr(request.user, 'role', '') == 'ADMIN':
            return redirect('/admin/')
        elif request.user.is_driver():
            return redirect('/drivers/')
        elif request.user.is_dispatcher():
            return redirect('manager_order_list')
            
    return render(request, 'accounts/role_selection.html')

def custom_login_view(request, role_type):
    """Xử lý đăng nhập cho từng vai trò"""
    if request.method == 'POST':
        # Loại bỏ khoảng trắng thừa ở 2 đầu số điện thoại/username
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            if not user.is_active:
                messages.error(request, "Tài khoản của bạn đã bị vô hiệu hóa!")
                return render(request, 'accounts/login.html', {'role_type': role_type})

            # 1. ĐĂNG NHẬP VỚI VAI TRÒ ADMIN HỆ THỐNG
            if role_type == 'admin':
                if user.is_superuser or user.is_staff or getattr(user, 'role', '') == 'ADMIN':
                    login(request, user)
                    return redirect('/admin/')
                else:
                    messages.error(request, "Tài khoản không có quyền Quản trị hệ thống!")

            # 2. ĐĂNG NHẬP VỚI VAI TRÒ TÀI XẾ
            elif role_type == 'driver':
                if user.is_driver():
                    login(request, user)
                    return redirect('/drivers/')
                else:
                    messages.error(request, "Tài khoản này không phải là Tài xế!")

            # 3. ĐĂNG NHẬP VỚI VAI TRÒ ĐIỀU PHỐI VIÊN
            elif role_type == 'dispatcher':
                if user.is_dispatcher():
                    login(request, user)
                    return redirect('manager_order_list')
                else:
                    messages.error(request, "Tài khoản này không phải là Điều phối viên!")
            else:
                messages.error(request, "Vai trò đăng nhập không hợp lệ!")
        else:
            messages.error(request, "Số điện thoại hoặc mật khẩu không chính xác.")

    return render(request, 'accounts/login.html', {'role_type': role_type})

def logout_view(request):
    logout(request)
    return redirect('role_selection')

def register_view(request):
    """Trang đăng ký tài khoản đầy đủ cho Tài xế và Điều phối viên"""
    if request.method == 'POST':
        # Lấy SĐT từ input 'username' hoặc 'phone' và xóa khoảng trắng
        phone = (request.POST.get('username') or request.POST.get('phone', '')).strip()
        password = request.POST.get('password', '')
        password_confirm = request.POST.get('password_confirm', '')
        role = request.POST.get('role', 'DRIVER')
        full_name = request.POST.get('full_name', '').strip()

        if password != password_confirm:
            messages.error(request, "Mật khẩu xác nhận không khớp!")
            return render(request, 'accounts/register.html')

        if not phone:
            messages.error(request, "Vui lòng nhập số điện thoại đăng ký!")
            return render(request, 'accounts/register.html')

        if User.objects.filter(username=phone).exists():
            messages.error(request, f"Số điện thoại {phone} đã được đăng ký tài khoản!")
            return render(request, 'accounts/register.html')
        
        if role == 'DISPATCHER' and not full_name:
            full_name = phone

        # Dùng Số điện thoại làm username đăng nhập
        user = User(
            username=phone,
            role=role,
            full_name=full_name, 
            dob=request.POST.get('dob') or None,
            gender=request.POST.get('gender', 'NAM'),
            id_card_number=request.POST.get('id_card_number', '').strip(),
            address=request.POST.get('address', '').strip(),
        )
        user.set_password(password)

        # Lưu file ảnh nếu có đăng tải
        if 'id_card_front_image' in request.FILES:
            user.id_card_front_image = request.FILES['id_card_front_image']
        if 'id_card_back_image' in request.FILES:
            user.id_card_back_image = request.FILES['id_card_back_image']
        if 'avatar_image' in request.FILES:
            user.avatar_image = request.FILES['avatar_image']

        user.save()
        messages.success(request, f"Đăng ký tài khoản thành công! Bạn có thể đăng nhập bằng SĐT {phone}.")
        
        login_url = '/login/driver/' if role == 'DRIVER' else '/login/dispatcher/'
        return redirect(login_url)

    return render(request, 'accounts/register.html')

@login_required
def change_password_view(request):
    """Trang đổi mật khẩu chung"""
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Đổi mật khẩu thành công!")
            
            if user.is_superuser or getattr(user, 'role', '') == 'ADMIN':
                return redirect('/admin/')
            elif user.is_driver():
                return redirect('/drivers/')
            return redirect('manager_order_list')
        else:
            messages.error(request, "Mật khẩu cũ không chính xác hoặc mật khẩu mới chưa đúng định dạng.")
    else:
        form = PasswordChangeForm(request.user)
    
    return render(request, 'accounts/change_password.html', {'form': form})