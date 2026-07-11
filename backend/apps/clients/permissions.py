from rest_framework import permissions
from apps.users.models import ROLE_CHOICES
from apps.clients.models import CustomerUser


class CanManageCustomerUsersPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        return (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
            or self._is_customer_user(request.user)
        )

    def has_object_permission(self, request, view, obj):
        """
        Check if user can manage the specific customer user object.
        """
        if request.user.is_superuser:
            return True

        if request.user.is_admin() or request.user.is_project_manager():
            return True

        if self._is_customer_user(request.user):
            customer_user = CustomerUser.objects.filter(
                email=request.user.email
            ).first()
            return bool(customer_user and obj.client == customer_user.client)

        return False

    def _is_customer_user(self, user):
        """Check if user is a customer user using email to avoid pk collisions"""
        return CustomerUser.objects.filter(email=user.email).exists()


class CanViewCustomerUsersPermission(permissions.BasePermission):

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        return (
            request.user.is_admin()
            or request.user.is_project_manager()
            or request.user.is_superuser
            or self._is_customer_user(request.user)
        )

    def has_object_permission(self, request, view, obj):
        """
        Check if user can view the specific customer user object.
        """
        if request.user.is_superuser:
            return True

        if request.user.is_admin() or request.user.is_project_manager():
            return True

        if self._is_customer_user(request.user):
            customer_user = CustomerUser.objects.filter(
                email=request.user.email
            ).first()
            return bool(customer_user and obj.client == customer_user.client)

        return False

    def _is_customer_user(self, user):
        """Check if user is a customer user using email to avoid pk collisions"""
        from apps.clients.models import CustomerUser

        return CustomerUser.objects.filter(email=user.email).exists()
