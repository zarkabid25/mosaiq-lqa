from django.contrib.auth import get_user_model
from rest_framework import serializers
from apps.clients.models import CustomerUser
from django.utils import timezone
from datetime import timedelta
import secrets
from django.conf import settings
from apps.clients.models import ClientProfile
from apps.users.choices.CustomUser import ROLE_CHOICES
from apps.clients.models import Client, ClientProfile

User = get_user_model()


class ClientRegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    display_name = serializers.CharField(required=False, allow_blank=True)
    client_name = serializers.CharField()

    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email already exists")
        return value

    def validate_client_name(self, value):
        # Validate client name uniqueness
        if Client.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("A client with this name already exists")
        return value

    def create(self, validated_data):
        # Create client first
        client = Client.objects.create(
            name=validated_data["client_name"], is_active=True
        )

        # Create user
        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            display_name=validated_data.get("display_name", ""),
            role=ROLE_CHOICES.CLIENT,
        )

        # Create client profile
        client_profile = ClientProfile.objects.create(
            user=user, client=client, is_primary=True
        )

        return {"user": user, "client_profile": client_profile, "client": client}


class ClientRegistrationResponseSerializer(serializers.Serializer):
    user = serializers.SerializerMethodField()
    client_profile = serializers.SerializerMethodField()
    client = serializers.SerializerMethodField()

    def get_user(self, obj):
        user = obj["user"]
        return {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "display_name": user.display_name,
            "role": user.role,
        }

    def get_client_profile(self, obj):
        client_profile = obj["client_profile"]
        return {
            "id": client_profile.id,
            "is_primary": client_profile.is_primary,
            "created_at": client_profile.created_at,
        }

    def get_client(self, obj):
        client = obj["client"]
        return {"id": client.id, "name": client.name, "is_active": client.is_active}


class ClientProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.ReadOnlyField(source="user.email")
    client_name = serializers.ReadOnlyField(source="client.name")

    class Meta:
        model = ClientProfile
        fields = [
            "id",
            "user",
            "user_email",
            "client",
            "client_name",
            "is_primary",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]




class CustomerUserCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating customer users"""

    class Meta:
        model = CustomerUser
        fields = ["id", "email", "client", "full_name", "is_active", "date_joined"]
        read_only_fields = ["id", "date_joined"]
        # Disable model-level UniqueValidator so we can implement conditional uniqueness in validate_email
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value):
        """Validate email uniqueness and blocked domains"""
        # Allow re-creation if an existing record is inactive
        if CustomerUser.objects.filter(email=value, is_active=True).exists():
            raise serializers.ValidationError(
                "A customer user with this email already exists."
            )
        # Block argosmultilingual.com domain
        domain = value.split("@")[-1].lower() if value and "@" in value else ""
        if domain == "argosmultilingual.com":
            raise serializers.ValidationError(
                "Users with domain 'argosmultilingual.com' are not allowed. Please use Microsoft login."
            )
        return value

    def validate_client(self, value):
        """Validate client exists and is active. Restrict customer users to their own client only.
        Admins/PMs/Superusers are allowed to create for any client.
        """

# WARNING: Potential circular import detected. Consider refactoring.

        if not value.is_active:
            raise serializers.ValidationError("Cannot create user for inactive client.")

        request = self.context.get("request")
        if not request or not getattr(request, "user", None):
            return value

        user = request.user
        # Bypass restriction for privileged roles
        if (
            getattr(user, "is_superuser", False)
            or getattr(user, "is_staff", False)
            or getattr(user, "is_admin", lambda: False)()
            or getattr(user, "is_project_manager", lambda: False)()
        ):
            return value

        # For customer users, ensure they can only create within their own client organization
        requester_customer = CustomerUser.objects.filter(email=user.email).first()
        if requester_customer and value != requester_customer.client:
            raise serializers.ValidationError(
                "You can only create users for your own client organization."
            )

        return value

    def create(self, validated_data):
        """Create customer user with invitation token; reactivate if same email inactive"""
        invitation_token = secrets.token_urlsafe(32)
        invitation_expires_at = timezone.now() + timedelta(days=7)  # 7 days expiry

        # Reactivate existing inactive user with same email
        existing = CustomerUser.objects.filter(
            email=validated_data.get("email"), is_active=False
        ).first()
        if existing:
            existing.is_active = True
            existing.client = validated_data.get("client", existing.client)
            existing.full_name = validated_data.get("full_name") or existing.full_name
            existing.invitation_token = invitation_token
            existing.invitation_expires_at = invitation_expires_at
            existing.invitation_sent_at = timezone.now()
            existing.save()
            return existing

        return CustomerUser.objects.create(
            **validated_data,
            invitation_token=invitation_token,
            invitation_expires_at=invitation_expires_at,
            invitation_sent_at=timezone.now(),
        )


class CustomerUserUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating customer users"""

    class Meta:
        model = CustomerUser
        fields = ["id", "email", "full_name", "is_active"]
        read_only_fields = ["id", "email"]  # Email cannot be changed

    def validate(self, data):
        """Validate update data"""
        request = self.context.get("request")
        if request and request.user:
            if self.instance and request.user == self.instance:
                if "is_active" in data and not data["is_active"]:
                    raise serializers.ValidationError(
                        "You cannot deactivate your own account."
                    )

        return data

    def update(self, instance, validated_data):
        """Update customer user"""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class CustomerUserInvitationSerializer(serializers.ModelSerializer):
    """Serializer for customer user invitation response"""

    client_name = serializers.CharField(source="client.name", read_only=True)
    invitation_url = serializers.SerializerMethodField()

    class Meta:
        model = CustomerUser
        fields = [
            "id",
            "email",
            "client",
            "client_name",
            "full_name",
            "invitation_token",
            "invitation_expires_at",
            "invitation_url",
        ]
        read_only_fields = [
            "id",
            "invitation_token",
            "invitation_expires_at",
            "invitation_url",
        ]

    def get_invitation_url(self, obj):
        """Generate invitation URL using frontend URL from settings"""
        if obj.invitation_token:

            return f"{settings.FRONTEND_URL}/client-setup-password?token={obj.invitation_token}"
        return None


class CustomerUserPasswordSetupSerializer(serializers.Serializer):
    """Serializer for setting customer user or PM/Admin password"""

    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    _user_type = "client"  # default

    def validate_token(self, value):
        """Validate invitation token — checks CustomerUser first, then Redis cache for PM/Admin"""
        from django.core.cache import cache
        from django.contrib.auth import get_user_model

        token = value.strip() if value else ""
        if not token:
            raise serializers.ValidationError("Token is required.")

        # Try CustomerUser (client) first
        try:
            user = CustomerUser.objects.get(invitation_token=token)

            if user.is_invitation_expired():
                raise serializers.ValidationError(
                    f"Invitation token has expired. Expired on: {user.invitation_expires_at.strftime('%Y-%m-%d %H:%M:%S') if user.invitation_expires_at else 'Unknown'}."
                )

            if user.has_usable_password():
                raise serializers.ValidationError(
                    "This invitation token has already been used. Password has already been set for this account."
                )

            if not user.is_active:
                raise serializers.ValidationError(
                    "Invalid invitation token. User account is inactive."
                )

            self._user_type = "client"
            return token
        except CustomerUser.DoesNotExist:
            pass

        # Try Redis cache for PM/Admin users (CustomUser)
        cache_key = f"user_invitation_{token}"
        invitation_data = cache.get(cache_key)
        if invitation_data:
            User = get_user_model()
            user_id = invitation_data.get("user_id")
            try:
                user = User.objects.get(id=user_id)
                if user.has_usable_password():
                    raise serializers.ValidationError(
                        "This invitation token has already been used. Password has already been set for this account."
                    )
                self._user_type = "main"
                return token
            except User.DoesNotExist:
                pass

        raise serializers.ValidationError(
            "Invalid invitation token. Token not found."
        )

    def validate(self, data):
        """Validate password confirmation"""
        if data["password"] != data["password_confirm"]:
            raise serializers.ValidationError("Passwords do not match.")
        return data

    def save(self):
        """Set password and activate user"""
        from django.core.cache import cache
        from django.contrib.auth import get_user_model

        token = self.validated_data["token"]
        password = self.validated_data["password"]

        if self._user_type == "client":
            user = CustomerUser.objects.get(invitation_token=token)
            user.set_password(password)
            user.invitation_token = None
            user.invitation_expires_at = None
            user.save()
        else:
            # PM/Admin user from Redis cache
            cache_key = f"user_invitation_{token}"
            invitation_data = cache.get(cache_key)
            User = get_user_model()
            user = User.objects.get(id=invitation_data["user_id"])
            user.set_password(password)
            user.status = "active"
            user.save()
            cache.delete(cache_key)

        return user


class CustomerUserListSerializer(serializers.ModelSerializer):
    """Serializer for listing customer users"""

    client_name = serializers.CharField(source="client.name", read_only=True)
    name = serializers.SerializerMethodField()
    has_password = serializers.SerializerMethodField()
    invitation_status = serializers.SerializerMethodField()

    class Meta:
        model = CustomerUser
        fields = [
            "id",
            "email",
            "client",
            "client_name",
            "full_name",
            "name",
            "is_active",
            "has_password",
            "invitation_status",
            "date_joined",
            "invitation_sent_at",
        ]

    def get_name(self, obj):
        """Get name"""
        return obj.get_name()

    def get_has_password(self, obj):
        """Check if user has set password"""
        return obj.has_usable_password()

    def get_invitation_status(self, obj):
        """Get invitation status"""
        if obj.has_usable_password():
            return "activated"
        elif obj.is_invitation_valid():
            return "invited"
        elif obj.is_invitation_expired():
            return "expired"
        else:
            return "pending"


class ClientSerializer(serializers.ModelSerializer):
    user_count = serializers.SerializerMethodField()
    project_count = serializers.SerializerMethodField()

    class Meta:
        model = Client
        fields = ["id", "uuid", "slug", "name", "created_at", "user_count", "project_count"]
        read_only_fields = ["created_at", "updated_at", "uuid", "slug"]

    def get_user_count(self, obj):
        # Use ORM annotation when available (list view), else query directly
        if hasattr(obj, "user_count"):
            return obj.user_count
        return obj.customer_users.filter(is_active=True).count()

    def get_project_count(self, obj):
        # Use ORM annotation when available (list view), else query directly
        if hasattr(obj, "project_count"):
            return obj.project_count
        from apps.projects.models import Project
        return Project.objects.filter(client__client=obj, is_deleted=False).count()

    def validate_name(self, value):
        """
        Validate name is unique among active, non-deleted clients (case-insensitive)
        """
        queryset = Client.objects.filter(
            name__iexact=value, is_deleted=False, is_active=True
        )

        # Exclude current instance if updating
        if self.instance:
            queryset = queryset.exclude(id=self.instance.id)

        if queryset.exists():
            raise serializers.ValidationError("A client with this name already exists.")
        return value


class ClientDetailSerializer(ClientSerializer):
    users = serializers.SerializerMethodField()
    invite_pending_count = serializers.SerializerMethodField()

    class Meta(ClientSerializer.Meta):
        fields = ClientSerializer.Meta.fields + ["users", "invite_pending_count"]

    def get_users(self, obj):
        return [
            {
                "id": profile.user.id,
                "email": profile.user.email,
                "is_primary": profile.is_primary,
                "created_at": profile.created_at,
            }
            for profile in obj.client_profiles.filter(is_deleted=False)
            .select_related("user")
            .all()
        ]

    def get_invite_pending_count(self, obj):
        from django.utils import timezone
        return obj.customer_users.filter(
            invitation_token__isnull=False,
            invitation_expires_at__gt=timezone.now(),
            password="!",
        ).count()


class ClientProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(write_only=True)

    class Meta:
        model = ClientProfile
        fields = ["id", "user_email", "is_primary", "created_at"]
        read_only_fields = ["created_at"]

    def validate_user_email(self, value):
        try:
            User.objects.get(email=value)
        except User.DoesNotExist:
            raise serializers.ValidationError("User with this email does not exist.")
        return value

    def create(self, validated_data):
        user_email = validated_data.pop("user_email")
        user = User.objects.get(email=user_email)
        validated_data["user"] = user

        # Check if this user already has a profile with this client
        if ClientProfile.objects.filter(
            user=user, client=validated_data["client"], is_deleted=False
        ).exists():
            raise serializers.ValidationError(
                "User is already associated with this client."
            )

        return super().create(validated_data)

class ClientRegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    display_name = serializers.CharField(required=False, allow_blank=True)
    client_name = serializers.CharField()

    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email already exists")
        return value

    def validate_client_name(self, value):
        # Validate client name uniqueness
        if Client.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("A client with this name already exists")
        return value

    def create(self, validated_data):
        # Create client first
        client = Client.objects.create(
            name=validated_data["client_name"], is_active=True
        )

        # Create user
        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            display_name=validated_data.get("display_name", ""),
            role=ROLE_CHOICES.CLIENT,
        )

        # Create client profile
        client_profile = ClientProfile.objects.create(
            user=user, client=client, is_primary=True
        )

        return {"user": user, "client_profile": client_profile, "client": client}


class ClientRegistrationResponseSerializer(serializers.Serializer):
    user = serializers.SerializerMethodField()
    client_profile = serializers.SerializerMethodField()
    client = serializers.SerializerMethodField()

    def get_user(self, obj):
        user = obj["user"]
        return {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "display_name": user.display_name,
            "role": user.role,
        }

    def get_client_profile(self, obj):
        client_profile = obj["client_profile"]
        return {
            "id": client_profile.id,
            "is_primary": client_profile.is_primary,
            "created_at": client_profile.created_at,
        }

    def get_client(self, obj):
        client = obj["client"]
        return {"id": client.id, "name": client.name, "is_active": client.is_active}


class ClientProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.ReadOnlyField(source="user.email")
    client_name = serializers.ReadOnlyField(source="client.name")

    class Meta:
        model = ClientProfile
        fields = [
            "id",
            "user",
            "user_email",
            "client",
            "client_name",
            "is_primary",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

class ClientSerializer(serializers.ModelSerializer):
    user_count = serializers.SerializerMethodField()
    project_count = serializers.SerializerMethodField()

    class Meta:
        model = Client
        fields = ["id", "uuid", "slug", "name", "created_at", "user_count", "project_count"]
        read_only_fields = ["created_at", "updated_at", "uuid", "slug"]

    def get_user_count(self, obj):
        # Use ORM annotation when available (list view), else query directly
        if hasattr(obj, "user_count"):
            return obj.user_count
        return obj.customer_users.filter(is_active=True).count()

    def get_project_count(self, obj):
        # Use ORM annotation when available (list view), else query directly
        if hasattr(obj, "project_count"):
            return obj.project_count
        from apps.projects.models import Project
        return Project.objects.filter(client__client=obj, is_deleted=False).count()

    def validate_name(self, value):
        """
        Validate name is unique among active, non-deleted clients (case-insensitive)
        """
        queryset = Client.objects.filter(
            name__iexact=value, is_deleted=False, is_active=True
        )

        # Exclude current instance if updating
        if self.instance:
            queryset = queryset.exclude(id=self.instance.id)

        if queryset.exists():
            raise serializers.ValidationError("A client with this name already exists.")
        return value


class ClientDetailSerializer(ClientSerializer):
    users = serializers.SerializerMethodField()
    invite_pending_count = serializers.SerializerMethodField()

    class Meta(ClientSerializer.Meta):
        fields = ClientSerializer.Meta.fields + ["users", "invite_pending_count"]

    def get_users(self, obj):
        return [
            {
                "id": profile.user.id,
                "email": profile.user.email,
                "is_primary": profile.is_primary,
                "created_at": profile.created_at,
            }
            for profile in obj.client_profiles.filter(is_deleted=False)
            .select_related("user")
            .all()
        ]

    def get_invite_pending_count(self, obj):
        from django.utils import timezone
        return obj.customer_users.filter(
            invitation_token__isnull=False,
            invitation_expires_at__gt=timezone.now(),
            password="!",
        ).count()


class ClientProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(write_only=True)

    class Meta:
        model = ClientProfile
        fields = ["id", "user_email", "is_primary", "created_at"]
        read_only_fields = ["created_at"]

    def validate_user_email(self, value):
        try:
            User.objects.get(email=value)
        except User.DoesNotExist:
            raise serializers.ValidationError("User with this email does not exist.")
        return value

    def create(self, validated_data):
        user_email = validated_data.pop("user_email")
        user = User.objects.get(email=user_email)
        validated_data["user"] = user

        # Check if this user already has a profile with this client
        if ClientProfile.objects.filter(
            user=user, client=validated_data["client"], is_deleted=False
        ).exists():
            raise serializers.ValidationError(
                "User is already associated with this client."
            )

        return super().create(validated_data)


class CustomerUserCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating customer users"""

    class Meta:
        model = CustomerUser
        fields = ["id", "email", "client", "full_name", "is_active", "date_joined"]
        read_only_fields = ["id", "date_joined"]
        # Disable model-level UniqueValidator so we can implement conditional uniqueness in validate_email
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value):
        """Validate email uniqueness and blocked domains"""
        # Allow re-creation if an existing record is inactive
        if CustomerUser.objects.filter(email=value, is_active=True).exists():
            raise serializers.ValidationError(
                "A customer user with this email already exists."
            )
        # Block argosmultilingual.com domain
        domain = value.split("@")[-1].lower() if value and "@" in value else ""
        if domain == "argosmultilingual.com":
            raise serializers.ValidationError(
                "Users with domain 'argosmultilingual.com' are not allowed. Please use Microsoft login."
            )
        return value

    def validate_client(self, value):
        """Validate client exists and is active. Restrict customer users to their own client only.
        Admins/PMs/Superusers are allowed to create for any client.
        """
        if not value.is_active:
            raise serializers.ValidationError("Cannot create user for inactive client.")

        request = self.context.get("request")
        if not request or not getattr(request, "user", None):
            return value

        user = request.user
        # Bypass restriction for privileged roles
        if (
            getattr(user, "is_superuser", False)
            or getattr(user, "is_staff", False)
            or getattr(user, "is_admin", lambda: False)()
            or getattr(user, "is_project_manager", lambda: False)()
        ):
            return value

        # For customer users, ensure they can only create within their own client organization
        requester_customer = CustomerUser.objects.filter(email=user.email).first()
        if requester_customer and value != requester_customer.client:
            raise serializers.ValidationError(
                "You can only create users for your own client organization."
            )

        return value

    def create(self, validated_data):
        """Create customer user with invitation token; reactivate if same email inactive"""
        invitation_token = secrets.token_urlsafe(32)
        invitation_expires_at = timezone.now() + timedelta(days=7)  # 7 days expiry

        # Reactivate existing inactive user with same email
        existing = CustomerUser.objects.filter(
            email=validated_data.get("email"), is_active=False
        ).first()
        if existing:
            existing.is_active = True
            existing.client = validated_data.get("client", existing.client)
            existing.full_name = validated_data.get("full_name") or existing.full_name
            existing.invitation_token = invitation_token
            existing.invitation_expires_at = invitation_expires_at
            existing.invitation_sent_at = timezone.now()
            existing.save()
            return existing

        return CustomerUser.objects.create(
            **validated_data,
            invitation_token=invitation_token,
            invitation_expires_at=invitation_expires_at,
            invitation_sent_at=timezone.now(),
        )


class CustomerUserUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating customer users"""

    class Meta:
        model = CustomerUser
        fields = ["id", "email", "full_name", "is_active"]
        read_only_fields = ["id", "email"]  # Email cannot be changed

    def validate(self, data):
        """Validate update data"""
        request = self.context.get("request")
        if request and request.user:
            if self.instance and request.user == self.instance:
                if "is_active" in data and not data["is_active"]:
                    raise serializers.ValidationError(
                        "You cannot deactivate your own account."
                    )

        return data

    def update(self, instance, validated_data):
        """Update customer user"""
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class CustomerUserInvitationSerializer(serializers.ModelSerializer):
    """Serializer for customer user invitation response"""

    client_name = serializers.CharField(source="client.name", read_only=True)
    invitation_url = serializers.SerializerMethodField()

    class Meta:
        model = CustomerUser
        fields = [
            "id",
            "email",
            "client",
            "client_name",
            "full_name",
            "invitation_token",
            "invitation_expires_at",
            "invitation_url",
        ]
        read_only_fields = [
            "id",
            "invitation_token",
            "invitation_expires_at",
            "invitation_url",
        ]

    def get_invitation_url(self, obj):
        """Generate invitation URL using frontend URL from settings"""
        if obj.invitation_token:

            return f"{settings.FRONTEND_URL}/client-setup-password?token={obj.invitation_token}"
        return None


class CustomerUserPasswordSetupSerializer(serializers.Serializer):
    """Serializer for setting customer user or PM/Admin password"""

    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    _user_type = "client"  # default

    def validate_token(self, value):
        """Validate invitation token — checks CustomerUser first, then Redis cache for PM/Admin"""
        from django.core.cache import cache
        from django.contrib.auth import get_user_model

        token = value.strip() if value else ""
        if not token:
            raise serializers.ValidationError("Token is required.")

        # Try CustomerUser (client) first
        try:
            user = CustomerUser.objects.get(invitation_token=token)

            if user.is_invitation_expired():
                raise serializers.ValidationError(
                    f"Invitation token has expired. Expired on: {user.invitation_expires_at.strftime('%Y-%m-%d %H:%M:%S') if user.invitation_expires_at else 'Unknown'}."
                )

            if user.has_usable_password():
                raise serializers.ValidationError(
                    "This invitation token has already been used. Password has already been set for this account."
                )

            if not user.is_active:
                raise serializers.ValidationError(
                    "Invalid invitation token. User account is inactive."
                )

            self._user_type = "client"
            return token
        except CustomerUser.DoesNotExist:
            pass

        # Try Redis cache for PM/Admin users (CustomUser)
        cache_key = f"user_invitation_{token}"
        invitation_data = cache.get(cache_key)
        if invitation_data:
            User = get_user_model()
            user_id = invitation_data.get("user_id")
            try:
                user = User.objects.get(id=user_id)
                if user.has_usable_password():
                    raise serializers.ValidationError(
                        "This invitation token has already been used. Password has already been set for this account."
                    )
                self._user_type = "main"
                return token
            except User.DoesNotExist:
                pass

        raise serializers.ValidationError(
            "Invalid invitation token. Token not found."
        )

    def validate(self, data):
        """Validate password confirmation"""
        if data["password"] != data["password_confirm"]:
            raise serializers.ValidationError("Passwords do not match.")
        return data

    def save(self):
        """Set password and activate user"""
        from django.core.cache import cache
        from django.contrib.auth import get_user_model

        token = self.validated_data["token"]
        password = self.validated_data["password"]

        if self._user_type == "client":
            user = CustomerUser.objects.get(invitation_token=token)
            user.set_password(password)
            user.invitation_token = None
            user.invitation_expires_at = None
            user.save()
        else:
            # PM/Admin user from Redis cache
            cache_key = f"user_invitation_{token}"
            invitation_data = cache.get(cache_key)
            User = get_user_model()
            user = User.objects.get(id=invitation_data["user_id"])
            user.set_password(password)
            user.status = "active"
            user.save()
            cache.delete(cache_key)

        return user


class CustomerUserListSerializer(serializers.ModelSerializer):
    """Serializer for listing customer users"""

    client_name = serializers.CharField(source="client.name", read_only=True)
    name = serializers.SerializerMethodField()
    has_password = serializers.SerializerMethodField()
    invitation_status = serializers.SerializerMethodField()

    class Meta:
        model = CustomerUser
        fields = [
            "id",
            "email",
            "client",
            "client_name",
            "full_name",
            "name",
            "is_active",
            "has_password",
            "invitation_status",
            "date_joined",
            "invitation_sent_at",
        ]

    def get_name(self, obj):
        """Get name"""
        return obj.get_name()

    def get_has_password(self, obj):
        """Check if user has set password"""
        return obj.has_usable_password()

    def get_invitation_status(self, obj):
        """Get invitation status"""
        if obj.has_usable_password():
            return "activated"
        elif obj.is_invitation_valid():
            return "invited"
        elif obj.is_invitation_expired():
            return "expired"
        else:
            return "pending"
