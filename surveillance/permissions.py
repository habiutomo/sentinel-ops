"""Mixin dan decorator untuk kontrol akses berbasis peran."""
from functools import wraps

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import User


def _allowed(user, roles):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.role in roles


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Batasi view kelas hanya untuk peran tertentu."""

    allowed_roles = ()

    def test_func(self):
        return _allowed(self.request.user, self.allowed_roles)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(self.request.get_full_path(), self.get_login_url(), self.get_redirect_field_name())
        raise PermissionDenied("Anda tidak memiliki izin untuk mengakses halaman ini.")


class OperatorRequiredMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.ADMIN, User.Role.OPERATOR)


class AdminRequiredMixin(RoleRequiredMixin):
    allowed_roles = (User.Role.ADMIN,)


def role_required(*roles):
    """Decorator untuk function-based view."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not _allowed(request.user, roles):
                raise PermissionDenied("Anda tidak memiliki izin untuk melakukan aksi ini.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


operator_required = role_required(User.Role.ADMIN, User.Role.OPERATOR)
admin_required = role_required(User.Role.ADMIN)
