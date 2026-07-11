"""
Consolidated Serializers for Users App
Source files: 9
"""

# MeSerializer.py

# master_app/serializers/user.py

from rest_framework import serializers
from apps.users.models import (
    CustomUser,
)  # or from django.contrib.auth import get_user_model


class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomUser
        fields = [
            "id",
            "uuid",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "role",
            "date_joined",
        ]
        read_only_fields = ["id", "uuid", "email", "date_joined", "role"]

# ==============================================================================
# PasswordSetupSerializer.py
# ==============================================================================

from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()


class PasswordSetupSerializer(serializers.Serializer):
    token = serializers.CharField(help_text="Invitation token from email")
    password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
        help_text="New password for the user",
    )
    password_confirm = serializers.CharField(
        write_only=True, help_text="Confirm the new password"
    )

    def validate_token(self, value):
        """Validate invitation token"""
        cache_key = f"user_invitation_{value}"
        invitation_data = cache.get(cache_key)

        if not invitation_data:
            raise serializers.ValidationError("Invalid or expired invitation token.")

        # Check if token is expired
        expiry_str = invitation_data.get("expires_at")
        if expiry_str:
            expiry = timezone.datetime.fromisoformat(expiry_str.replace("Z", "+00:00"))
            if timezone.now() > expiry:
                # Clean up expired token
                cache.delete(cache_key)
                raise serializers.ValidationError("Invitation token has expired.")

        return value

    def validate_password_confirm(self, value):
        """Validate password confirmation"""
        password = self.initial_data.get("password")
        if password and value and password != value:
            raise serializers.ValidationError("Passwords do not match.")
        return value

    def validate(self, data):
        """Additional validation"""
        token = data.get("token")
        cache_key = f"user_invitation_{token}"
        invitation_data = cache.get(cache_key)

        if invitation_data:
            user_id = invitation_data.get("user_id")
            try:
                user = User.objects.get(id=user_id)
                if user.has_usable_password():
                    raise serializers.ValidationError(
                        "Password has already been set for this user."
                    )
            except User.DoesNotExist:
                raise serializers.ValidationError("User not found.")

        return data

    def save(self):
        """Set password and activate user"""
        token = self.validated_data["token"]
        password = self.validated_data["password"]

        cache_key = f"user_invitation_{token}"
        invitation_data = cache.get(cache_key)

        if invitation_data:
            user_id = invitation_data.get("user_id")
            user = User.objects.get(id=user_id)

            # Set password and activate user
            user.set_password(password)
            user.status = "active"
            user.save()

            # Clean up invitation token
            cache.delete(cache_key)

            return user

        raise serializers.ValidationError("Invalid invitation token.")

# ==============================================================================
# PasswordUpdateSerializer.py
# ==============================================================================

from apps.clients.models import CustomerUser
from rest_framework_simplejwt.tokens import AccessToken

User = get_user_model()


class PasswordUpdateSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True, help_text="Current password for verification"
    )
    new_password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
        help_text="New password for the user",
    )
    confirm_password = serializers.CharField(
        write_only=True, help_text="Confirm the new password"
    )

    def validate_current_password(self, value):
        """Validate current password"""
        request = self.context.get("request")
        if not request or not request.user:
            raise serializers.ValidationError("User not authenticated.")

        # Get user info from JWT token
        auth_header = request.META.get("HTTP_AUTHORIZATION", "")
        if not auth_header.startswith("Bearer "):
            raise serializers.ValidationError("Invalid authorization header.")

        token = auth_header.split(" ")[1]
        try:
            # Decode the token to get user info
            access_token = AccessToken(token)
            user_type = access_token.get("user_type", "regular")
            user_id = access_token.get("user_id")

            if not user_id:
                raise serializers.ValidationError("Invalid token - no user ID found.")

            if user_type == "client":
                # This is a client user
                try:
                    client_user = CustomerUser.objects.get(id=user_id)
                    if not client_user.check_password(value):
                        raise serializers.ValidationError(
                            "Current password is incorrect."
                        )
                except CustomerUser.DoesNotExist:
                    raise serializers.ValidationError("Client user not found.")
            else:
                # This is a regular user
                try:
                    user = User.objects.get(id=user_id)
                    if not user.check_password(value):
                        raise serializers.ValidationError(
                            "Current password is incorrect."
                        )
                except User.DoesNotExist:
                    raise serializers.ValidationError("User not found.")

            # Store user info for later use
            self.user_type = user_type
            self.user_id = user_id

        except Exception as e:
            raise serializers.ValidationError(f"Token validation failed: {str(e)}")

        return value

    def validate_confirm_password(self, value):
        """Validate password confirmation"""
        new_password = self.initial_data.get("new_password")
        if new_password and value and new_password != value:
            raise serializers.ValidationError("New passwords do not match.")
        return value

    def validate(self, data):
        """Additional validation"""
        new_password = data.get("new_password")
        current_password = data.get("current_password")

        if new_password == current_password:
            raise serializers.ValidationError(
                "New password must be different from current password."
            )

        return data

    def save(self):
        """Update password"""
        new_password = self.validated_data["new_password"]

        if hasattr(self, "user_type") and self.user_type == "client":
            # This is a client user
            client_user = CustomerUser.objects.get(id=self.user_id)
            client_user.set_password(new_password)
            client_user.save()
            return client_user
        else:
            # This is a regular user
            user = User.objects.get(id=self.user_id)
            user.set_password(new_password)
            user.save()
            return user

# ==============================================================================
# UserInvitationSerializer.py
# ==============================================================================

from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from apps.users.models import ROLE_CHOICES
from apps.users.services.user_invitation_service import UserInvitationService

User = get_user_model()


class UserInvitationSerializer(serializers.ModelSerializer):
    name = serializers.CharField(max_length=100, help_text="Display name of the user")
    email = serializers.EmailField(help_text="User's email address")
    role = serializers.ChoiceField(
        choices=ROLE_CHOICES.choices, help_text="Role to assign to the user"
    )

    class Meta:
        model = User
        fields = ["name", "email", "role"]

    def validate_email(self, value):
        """Validate email uniqueness and block disallowed domains"""
        # Use select_related to optimize the query
        if User.objects.filter(email=value).only("id").exists():
            raise serializers.ValidationError("A user with this email already exists.")
        # Block argosmultilingual.com domain
        domain = value.split("@")[-1].lower() if value and "@" in value else ""
        if domain == "argosmultilingual.com":
            raise serializers.ValidationError(
                "Users with domain 'argosmultilingual.com' are not allowed. Please use Microsoft login."
            )
        return value

    def validate_role(self, value):
        """Validate role based on requester permissions"""
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError("Authentication required.")

        requester = request.user

        # Only Admin and Project Managers can add users
        if not (
            requester.is_admin()
            or requester.is_project_manager()
            or requester.is_superuser
        ):
            raise serializers.ValidationError(
                "Only Admin and Project Managers can add users."
            )

        return value

    def validate(self, data):
        """Additional validation for role restrictions"""
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError("Authentication required.")

        requester = request.user
        role = data.get("role")

        # Admin and Project Managers can add any role
        if (
            requester.is_admin()
            or requester.is_project_manager()
            or requester.is_superuser
        ):
            return data

        return data

    def create(self, validated_data):
        """Create user and send invitation email asynchronously"""
        request = self.context.get("request")
        requester = request.user if request else None

        name = validated_data.pop("name")
        email = validated_data.pop("email")
        role = validated_data.pop("role")

        # Create user using the service
        user = UserInvitationService.create_invited_user(
            name=name, email=email, role=role, requester=requester
        )

        # Send invitation email asynchronously
        UserInvitationService.send_invitation_email_async(user, requester)

        return user

# ==============================================================================
# UserListSerializer.py
# ==============================================================================

from apps.projects.models import Project
from apps.languages.models import Language

from apps.users.choices.CustomUser import ROLE_CHOICES

User = get_user_model()


class UserListSerializer(serializers.ModelSerializer):
    """

# WARNING: Potential circular import detected. Consider refactoring.

    Serializer for user list with additional computed fields and profile details
    """

    full_name = serializers.SerializerMethodField()
    project_counter = serializers.SerializerMethodField()
    profile = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    invited_at = serializers.DateTimeField(source="date_joined", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "uuid",
            "email",
            "display_name",
            "first_name",
            "last_name",
            "full_name",
            "role",
            "project_counter",
            "status",
            "profile",
            "invited_at",
        ]
        read_only_fields = ["id", "uuid", "email", "role"]

    def get_full_name(self, obj):
        """Get user's full name"""
        return f"{obj.first_name} {obj.last_name}".strip()

    def get_status(self, obj):
        """Get user status from the status field"""
        return obj.status

    # def get_role_display(self, obj):
    #     """Get human-readable role display"""
    #     return obj.get_role_display() if hasattr(obj, 'get_role_display') else obj.role

    def get_project_counter(self, obj):
        """Get count of projects associated with user"""
        try:
            # print(obj)
            # print("="*100)
            if hasattr(obj, "role"):
                # print(obj.role)
                # print
                if obj.role.lower() == ROLE_CHOICES.PROJECT_MANAGER:
                    return Project.objects.filter(user=obj).count()
                    # print(obj.role)
                    return Project.objects.filter(user=obj).count()
                # elif obj.role.lower() == ROLE_CHOICES.ADMIN:
                #     return Project.objects.count()
                # elif obj.role == ROLE_CHOICES.VENDOR:
                #     return Project.objects.filter(vendor=obj).count()
                else:
                    return 0
            else:
                return 0

        except:
            return 0

    def get_profile(self, obj):
        """Get profile details based on user role"""
        try:
            # Check user role and get appropriate profile
            if hasattr(obj, "role"):
                role = obj.role.upper() if obj.role else ""

                if role == "PROJECT_MANAGER":
                    return self._get_basic_profile(obj)
                elif role == "ADMIN" or role == "STAFF":
                    return self._get_admin_profile(obj)
                else:
                    return self._get_basic_profile(obj)
            else:
                return self._get_basic_profile(obj)

        except Exception as e:
            import logging

            logger = logging.getLogger("apps.users.serializers")
            logger.error(f"Error getting profile for user {obj.id}: {str(e)}")
            return self._get_basic_profile(obj)

    def _get_admin_profile(self, user):
        """Get admin/staff profile details"""
        return {
            "type": "admin",
            "id": user.id,
            "permissions": self._get_user_permissions(user),
            "groups": self._get_user_groups(user),
            "is_superuser": user.is_superuser,
            "is_staff": user.is_staff,
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "date_joined": user.date_joined.isoformat(),
        }

    def _get_basic_profile(self, user):
        """Get basic profile for users without specific profiles"""
        return {
            "type": "basic",
            "id": user.id,
            "is_active": user.is_active,
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "date_joined": user.date_joined.isoformat(),
        }

    def _get_user_permissions(self, user):
        """Get user permissions for admin users"""
        try:
            if user.is_superuser:
                return ["all_permissions"]
            else:
                return [perm.codename for perm in user.user_permissions.all()]
        except:
            return []

    def _get_user_groups(self, user):
        """Get user groups for admin users"""
        try:
            return [group.name for group in user.groups.all()]
        except:
            return []

    def to_representation(self, instance):
        """Custom representation to handle null values"""
        data = super().to_representation(instance)

        # Handle display_name fallback
        if not data.get("display_name"):
            data["display_name"] = data.get("full_name", "")

        return data

# ==============================================================================
# UserRegisterSerializer.py
# ==============================================================================

# accounts/serializers.py



User = get_user_model()


class UserRegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = User
        fields = ["email", "password", "display_name", "role"]

    def create(self, validated_data):
        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data.get(
                "role", ROLE_CHOICES.PROJECT_MANAGER
            ),  # Default to CLIENT if not specified
            display_name=validated_data.get("display_name", None),
        )
        return user

# ==============================================================================
# UserSerializer.py
# ==============================================================================

# user_app/serializers.py (or similar)


User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "uuid",
            "email",
            "status",
            "display_name",
        ]  # customize to your user model
        read_only_fields = ["uuid"]

# ==============================================================================
# UserUpdateRequestSerializer.py
# ==============================================================================



class UserUpdateRequestSerializer(serializers.Serializer):
    """
    Request serializer for Swagger documentation of User Update API.
    Shows only fields we accept from clients: name and role.
    Both are optional; send either or both.
    """

    name = serializers.CharField(
        required=False, allow_blank=True, help_text="Display name of the user"
    )
    role = serializers.ChoiceField(
        choices=ROLE_CHOICES.choices, required=False, help_text="User role"
    )

# ==============================================================================
# UserUpdateSerializer.py
# ==============================================================================

from apps.users.models import CustomUser, ROLE_CHOICES, STATUS_CHOICES


class UserUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for updating user information.
    Allows updating name (maps to display_name) and role. Email cannot be changed.
    """

    name = serializers.CharField(
        source="display_name",
        required=False,
        allow_blank=True,
        help_text="Display name of the user",
    )
    email = serializers.EmailField(
        read_only=True, help_text="User's email address (cannot be changed)"
    )
    role = serializers.ChoiceField(choices=ROLE_CHOICES.choices, required=False)
    status = serializers.ChoiceField(choices=STATUS_CHOICES.choices, required=False)

    class Meta:
        model = CustomUser
        fields = [
            "id",
            "uuid",
            "name",
            "email",
            "first_name",
            "last_name",
            "role",
            "status",
            "is_active",
            "date_joined",
        ]
        read_only_fields = ["id", "uuid", "email", "date_joined"]  # Email cannot be changed

    def validate_role(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            current_user = request.user
            target_user = self.instance
            if (
                current_user.is_admin()
                or current_user.is_project_manager()
                or current_user.is_superuser
            ):
                return value
            if current_user == target_user:
                raise serializers.ValidationError("You cannot change your own role.")
            raise serializers.ValidationError(
                "You don't have permission to change user roles."
            )
        return value

    def validate_status(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            current_user = request.user
            target_user = self.instance
            if current_user == target_user and value == STATUS_CHOICES.INACTIVE:
                raise serializers.ValidationError(
                    "You cannot deactivate your own account."
                )
            if (
                current_user.is_admin()
                or current_user.is_project_manager()
                or current_user.is_superuser
            ):
                return value
            raise serializers.ValidationError(
                "You don't have permission to change user status."
            )
        return value

    def validate(self, data):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            current_user = request.user
            target_user = self.instance
            if current_user == target_user:
                allowed_fields = [
                    "name",
                    "first_name",
                    "last_name",
                ]  # Regular users can only update basic info
                restricted_fields = [
                    field for field in data.keys() if field not in allowed_fields
                ]
                if restricted_fields:
                    raise serializers.ValidationError(
                        f"You can only update your basic information. Cannot update: {', '.join(restricted_fields)}"
                    )
            elif (
                current_user.is_admin()
                or current_user.is_project_manager()
                or current_user.is_superuser
            ):
                return data
            else:
                raise serializers.ValidationError(
                    "You don't have permission to update other users."
                )
        return data

    def update(self, instance, validated_data):
        # Handle 'name' mapping to 'display_name'
        if "name" in validated_data:
            instance.display_name = validated_data.pop("name")
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance

