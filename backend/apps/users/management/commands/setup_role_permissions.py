from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth import get_user_model

User = get_user_model()


class Command(BaseCommand):
    help = "Set up role-based permissions and groups for the application"

    def handle(self, *args, **options):
        self.stdout.write("Setting up role-based permissions...")

        # Create groups for each role
        groups = self.create_role_groups()

        # Set up basic permissions for each group
        self.setup_basic_permissions(groups)

        self.stdout.write(
            self.style.SUCCESS("Successfully set up role-based permissions!")
        )

    def create_role_groups(self):
        """Create groups for each role"""
        groups = {}

        # Project Manager Group
        project_manager_group, created = Group.objects.get_or_create(
            name="Project Managers"
        )
        groups["project_manager"] = project_manager_group
        if created:
            self.stdout.write("Created Project Managers group")

        # Client Group
        client_group, created = Group.objects.get_or_create(name="Clients")
        groups["client"] = client_group
        if created:
            self.stdout.write("Created Clients group")

        # Translator Group
        translator_group, created = Group.objects.get_or_create(name="Translators")
        groups["translator"] = translator_group
        if created:
            self.stdout.write("Created Translators group")

        # Reviewer Group
        reviewer_group, created = Group.objects.get_or_create(name="Reviewers")
        groups["reviewer"] = reviewer_group
        if created:
            self.stdout.write("Created Reviewers group")

        return groups

    def setup_basic_permissions(self, groups):
        """Set up basic permissions for each group"""
        self.stdout.write("Setting up basic permissions...")

        try:
            # Get content types safely
            user_ct = ContentType.objects.get(app_label="users", model="customuser")

            # Basic permissions that exist
            permissions = []

            # Try to get common permissions
            try:
                permissions.extend(
                    [
                        Permission.objects.get(
                            content_type=user_ct, codename="add_customuser"
                        ),
                        Permission.objects.get(
                            content_type=user_ct, codename="change_customuser"
                        ),
                        Permission.objects.get(
                            content_type=user_ct, codename="view_customuser"
                        ),
                    ]
                )
            except Permission.DoesNotExist:
                self.stdout.write("Some user permissions not found, skipping...")

            # Assign permissions to groups
            if permissions:
                # Project Managers get all permissions
                groups["project_manager"].permissions.set(permissions)
                self.stdout.write("Assigned permissions to Project Managers group")

                # Clients get view and change permissions
                client_permissions = [
                    p
                    for p in permissions
                    if p.codename in ["view_customuser", "change_customuser"]
                ]
                if client_permissions:
                    groups["client"].permissions.set(client_permissions)
                    self.stdout.write("Assigned permissions to Clients group")

                # Translators and Reviewers get view permissions only
                view_permissions = [
                    p for p in permissions if p.codename == "view_customuser"
                ]
                if view_permissions:
                    groups["translator"].permissions.set(view_permissions)
                    groups["reviewer"].permissions.set(view_permissions)
                    self.stdout.write(
                        "Assigned view permissions to Translators and Reviewers groups"
                    )

        except ContentType.DoesNotExist:
            self.stdout.write(
                "Content types not found, skipping permission assignment..."
            )
        except Exception as e:
            self.stdout.write(f"Error setting up permissions: {e}")

    def assign_users_to_groups(self):
        """Assign existing users to appropriate groups based on their role"""
        self.stdout.write("Assigning users to groups...")

        try:
            # Get groups
            project_manager_group = Group.objects.get(name="Project Managers")
            client_group = Group.objects.get(name="Clients")
            translator_group = Group.objects.get(name="Translators")
            reviewer_group = Group.objects.get(name="Reviewers")

            # Assign users based on their role
            for user in User.objects.all():
                # Remove user from all groups first
                user.groups.clear()

                # Assign to appropriate group based on role
                if user.role == "project_manager":
                    user.groups.add(project_manager_group)
                    self.stdout.write(
                        f"Assigned {user.email} to Project Managers group"
                    )
                elif user.role == "client":
                    user.groups.add(client_group)
                    self.stdout.write(f"Assigned {user.email} to Clients group")
                elif user.role == "translator":
                    user.groups.add(translator_group)
                    self.stdout.write(f"Assigned {user.email} to Translators group")
                elif user.role == "reviewer":
                    user.groups.add(reviewer_group)
                    self.stdout.write(f"Assigned {user.email} to Reviewers group")

            self.stdout.write("User group assignments completed")
        except Exception as e:
            self.stdout.write(f"Error assigning users to groups: {e}")
