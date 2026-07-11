
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, AuthenticationFailed
from apps.users.models import CustomUser
from apps.clients.models import CustomerUser


class DualUserJWTAuthentication(JWTAuthentication):
    """
    Custom JWT authentication that supports both CustomUser and CustomerUser models
    """

    def get_user(self, validated_token):
        """
        Get user from either CustomUser or CustomerUser based on token claims

        Args:
            validated_token: Validated JWT token

        Returns:
            User instance (CustomUser or CustomerUser)
        """
        try:
            user_id = validated_token.get("user_id")
            user_type = validated_token.get("user_type", "regular")

            if not user_id:
                raise InvalidToken(
                    "Token contained no recognizable user identification"
                )

            # Check user_type claim to determine which model to use
            if user_type == "client":
                # CustomerUser from customer_users table
                try:
                    user = CustomerUser.objects.get(id=user_id, is_active=True)
                    # Mark this as CustomerUser for later identification
                    user._is_customer_user = True
                    # Add role attribute for consistency
                    user.role = "client"
                    return user
                except CustomerUser.DoesNotExist:
                    raise AuthenticationFailed(
                        "Customer user not found or inactive", code="user_not_found"
                    )

            else:
                # Regular CustomUser from users_customuser table
                try:
                    user = CustomUser.objects.get(id=user_id, is_active=True)
                    # Mark this as regular user
                    user._is_customer_user = False
                    return user
                except CustomUser.DoesNotExist:
                    raise AuthenticationFailed(
                        "User not found or inactive", code="user_not_found"
                    )

        except KeyError:
            raise InvalidToken("Token contained no recognizable user identification")
