
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from apps.users.models import CustomUser
from apps.clients.models import CustomerUser
from rest_framework import serializers


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    # Override username field to use email
    username_field = "email"
    remember_me = serializers.BooleanField(
        default=False, required=False, write_only=True
    )

    def validate(self, attrs):
        """Validate credentials without requiring user_type"""
        email = attrs.get("email")
        password = attrs.get("password")

        remember_me = bool(attrs.get("remember_me", False))
        attrs["remember_me"] = remember_me

        if not email or not password:
            raise serializers.ValidationError('Must include "email" and "password".')

        # Try regular user first
        try:
            user = CustomUser.objects.get(email=email, is_active=True)
            if not user.check_password(password):
                raise serializers.ValidationError(
                    "No active account found with the given credentials"
                )
            self.user = user
            return attrs
        except CustomUser.DoesNotExist:
            pass

        # Fallback: try client user
        try:
            client_user = CustomerUser.objects.get(email=email, is_active=True)
            if not client_user.has_usable_password():
                raise serializers.ValidationError(
                    "Client user has not set a password yet. Please check your invitation email."
                )
            if not client_user.check_password(password):
                raise serializers.ValidationError(
                    "No active account found with the given credentials"
                )

            # Store the client user for the view to generate correct tokens
            self.client_user = client_user

            # For JWT compatibility, set a dummy CustomUser (claims will be overridden in the view)
            dummy_user = CustomUser.objects.first()
            if not dummy_user:
                raise serializers.ValidationError("System configuration error")
            self.user = dummy_user
            return attrs
        except CustomerUser.DoesNotExist:
            raise serializers.ValidationError(
                "No active account found with the given credentials"
            )

    @classmethod
    def get_token(cls, user):
        """Get token for authenticated user"""
        # For regular users, use the standard JWT token but add user_id
        token = super().get_token(user)
        token["user_id"] = user.id
        token["user_type"] = "regular"
        return token

    def _create_client_token(self, client_user):
        """Create a custom token for client users"""
        # Create a refresh token manually
        refresh = RefreshToken()

        # Add custom claims for client user
        refresh["email"] = client_user.email
        refresh["user_type"] = "client"
        refresh["role"] = "client"
        refresh["client_id"] = client_user.client.id
        refresh["client_name"] = client_user.client.name
        refresh["display_name"] = client_user.get_name()
        refresh["user_id"] = client_user.id

        return refresh


# Export all serializers from this module
__all__ = [
    'CustomTokenObtainPairSerializer',
]

