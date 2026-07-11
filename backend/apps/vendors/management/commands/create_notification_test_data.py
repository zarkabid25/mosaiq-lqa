"""
Django management command to create dummy data for testing job notification APIs.

This command creates:
- Test jobs with all required fields
- Job notifications for testing the notification system

Usage:
    python manage.py create_notification_test_data
    python manage.py create_notification_test_data --email user@example.com
    python manage.py create_notification_test_data --clear  # Clear existing test data first
"""

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta

from apps.vendors.models import JobNotification
from apps.jobs.models import Job
from apps.projects.models import Project
from apps.languages.models import Language
from apps.quality.models import QualityFramework
from apps.users.models import ROLE_CHOICES

User = get_user_model()


class Command(BaseCommand):
    help = 'Create dummy data for testing job notification APIs'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing test data before creating new data',
        )
        parser.add_argument(
            '--count',
            type=int,
            default=3,
            help='Number of test notifications to create (default: 3)',
        )
        parser.add_argument(
            '--email',
            type=str,
            help='Email of existing user to create notifications for',
        )

    def handle(self, *args, **options):
        clear_data = options['clear']
        notification_count = options['count']
        target_email = options.get('email')

        self.stdout.write(self.style.NOTICE('Starting to create notification test data...'))

        # Clear existing test data if requested
        if clear_data:
            self.stdout.write(self.style.WARNING('Clearing existing test data...'))
            JobNotification.objects.filter(
                job__name__startswith='TEST_JOB_'
            ).delete()
            Job.objects.filter(name__startswith='TEST_JOB_').delete()
            self.stdout.write(self.style.SUCCESS('✓ Test data cleared'))

        # Get or create linguist user(s)
        if target_email:
            linguist = self._get_user_by_email(target_email)
            if not linguist:
                self.stdout.write(self.style.ERROR(f'User with email {target_email} not found!'))
                return
            linguists = [linguist]
        else:
            linguists = self._create_test_linguists()
        
        # Get or create required dependencies
        source_language = self._get_or_create_language('en-US', 'English (US)')
        target_languages = [
            self._get_or_create_language('fr', 'French'),
            self._get_or_create_language('de', 'German'),
            self._get_or_create_language('es', 'Spanish'),
        ]
        
        # Get an existing quality framework (or None)
        quality_framework = self._get_existing_quality_framework()
        
        # Get existing projects (or None)
        projects = self._get_existing_projects()
        
        # Create test jobs with notifications
        self._create_test_jobs_and_notifications(
            linguists,
            projects,
            source_language,
            target_languages,
            quality_framework,
            notification_count
        )

        self.stdout.write(self.style.SUCCESS(f'\n✓ Successfully created {notification_count} test notifications!'))
        self.stdout.write(self.style.NOTICE('\nTest User(s):'))
        for i, linguist in enumerate(linguists, 1):
            self.stdout.write(f'  {i}. Email: {linguist.email}')
        
        self.stdout.write(self.style.NOTICE('\nYou can now test the notification APIs:'))
        self.stdout.write('  GET /api/vendors/notifications/')
        self.stdout.write('  GET /api/vendors/notifications/<id>/')
        self.stdout.write('  POST /api/vendors/notifications/<id>/action/ {"action": "accept"}')

    def _get_user_by_email(self, email):
        """Get existing user by email"""
        try:
            user = User.objects.get(email=email)
            self.stdout.write(self.style.SUCCESS(f'  ✓ Found user: {email} (role: {user.role})'))
            
            # Ensure user has linguist role for the notification APIs
            if user.role != ROLE_CHOICES.LINGUISTIC:
                self.stdout.write(self.style.WARNING(f'  ! User role is "{user.role}", updating to "linguist" for testing...'))
                user.role = ROLE_CHOICES.LINGUISTIC
                user.save()
                self.stdout.write(self.style.SUCCESS(f'  ✓ Updated user role to linguist'))
            
            return user
        except User.DoesNotExist:
            return None

    def _create_test_linguists(self):
        """Create test linguist users"""
        self.stdout.write('Creating test linguist users...')
        linguists = []
        
        for i in range(1, 4):
            email = f'test_linguist_{i}@example.com'
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    'first_name': 'Test',
                    'last_name': f'Linguist {i}',
                    'display_name': f'Test Linguist {i}',
                    'role': ROLE_CHOICES.LINGUISTIC,
                    'is_active': True,
                }
            )
            if created:
                user.set_password('testpass123')
                user.save()
                self.stdout.write(self.style.SUCCESS(f'  ✓ Created linguist: {email}'))
            else:
                self.stdout.write(f'  - Linguist already exists: {email}')
            
            linguists.append(user)
        
        return linguists

    def _get_or_create_language(self, code, name):
        """Get or create a language"""
        language, created = Language.objects.get_or_create(
            code=code,
            defaults={'name': name}
        )
        if created:
            self.stdout.write(f'  ✓ Created language: {name} ({code})')
        return language

    def _get_existing_quality_framework(self):
        """Get an existing quality framework - don't create new one"""
        framework = QualityFramework.objects.first()
        if framework:
            self.stdout.write(f'  ✓ Using existing quality framework: {framework.name}')
        else:
            self.stdout.write(self.style.WARNING('  ! No quality framework found, jobs will be created without one'))
        return framework

    def _get_existing_projects(self):
        """Get existing projects - don't create new ones"""
        projects = list(Project.objects.filter(is_deleted=False)[:3])
        if projects:
            self.stdout.write(f'  ✓ Using {len(projects)} existing projects')
            for p in projects:
                self.stdout.write(f'    - {p.project_name}')
        else:
            self.stdout.write(self.style.WARNING('  ! No projects found, jobs will be created without a project'))
        return projects if projects else [None]

    def _create_test_jobs_and_notifications(
        self, linguists, projects, source_language, target_languages, quality_framework, count
    ):
        """Create test jobs and notifications"""
        self.stdout.write(f'\nCreating {count} test jobs with notifications...')
        
        roles = ['reviewer_1', 'translator', 'reviewer_2', 'arbitrator']
        job_templates = [
            'Agilent InfinityLab LC Solutions',
            'HPLC System User Manual',
            'Shimadzu Equipment Guide',
            'Technical Specification Document',
            'Software Localization Project',
        ]
        
        notifications_created = 0
        
        for i in range(count):
            # Rotate through linguists and roles
            linguist = linguists[i % len(linguists)]
            role = roles[i % len(roles)]
            target_lang = target_languages[i % len(target_languages)]
            project = projects[i % len(projects)] if projects else None
            job_template = job_templates[i % len(job_templates)]
            
            # Create job
            job_name = f'TEST_JOB_{i+1}_{job_template}'
            
            # Build job defaults (handling optional fields)
            job_defaults = {
                'source_language': source_language,
                'target_language': target_lang,
                'description': f'Test job for notification system - Role: {role}',
                'status': 'ready',
                'is_draft': False,
                'total_words_count': 1000 + (i * 250),
            }
            
            # Only add optional fields if they exist
            if project:
                job_defaults['project'] = project
            if quality_framework:
                job_defaults['quality_framework'] = quality_framework
            
            job, created = Job.objects.get_or_create(
                name=job_name,
                defaults=job_defaults
            )
            
            # Assign linguist to appropriate role
            if role == 'reviewer_1' or role == 'reviewer_2':
                job.reviewer = linguist
                job.reviewer_1_status = 'assigned'
            elif role == 'translator':
                job.translator = linguist
                job.translator_status = 'assigned'
            elif role == 'arbitrator':
                job.arbitrator = linguist
                job.arbitrator_status = 'assigned'
            
            job.save()
            
            if created:
                self.stdout.write(self.style.SUCCESS(f'  ✓ Created job: {job_name}'))
            else:
                self.stdout.write(f'  - Job already exists: {job_name}')
            
            # Create notification
            notification, notif_created = JobNotification.objects.get_or_create(
                user=linguist,
                job=job,
                assigned_role=role,
                defaults={
                    'notification_type': 'job_assignment',
                    'status': 'pending',
                    'title': f'New Job Assignment: {job_template}',
                    'message': f'You have been assigned to {job_template} as {role.replace("_", " ").title()}',
                }
            )
            
            if notif_created:
                notifications_created += 1
                role_display = {
                    'reviewer_1': 'Reviewer Validation',
                    'translator': 'Translator',
                    'reviewer_2': 'Reviewer Reconciliation',
                    'arbitrator': 'Arbitrator',
                }.get(role, role)
                
                self.stdout.write(
                    self.style.SUCCESS(
                        f'  ✓ Created notification: {linguist.email} -> {job_name} ({role_display})'
                    )
                )
            else:
                self.stdout.write(f'  - Notification already exists for: {job_name}')
        
        self.stdout.write(self.style.SUCCESS(f'\nTotal notifications created: {notifications_created}'))
