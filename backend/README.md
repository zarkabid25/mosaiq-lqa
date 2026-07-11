# MosAIQ LQA Backend

A comprehensive Django-based backend system for Language Quality Assurance (LQA) and translation management.

## 🚀 Overview

MosAIQ LQA Backend is a robust Django REST API that provides comprehensive translation project management, job handling, and language quality assurance capabilities. The system supports multiple user roles, client management, and AI-powered translation assistance.

## ✨ Features

### 🔐 Authentication & Authorization
- JWT-based authentication with refresh tokens
- Role-based access control (PM, Client, Translator, Reviewer, Admin)
- Cookie-based token management
- Secure password handling

### 👥 User Management
- Multi-role user system
- Client profile management
- User-project associations
- Soft delete functionality

### 🏢 Client Management
- Client registration and management
- Client-user assignments
- Domain-based client identification
- Client profile customization

### 📋 Project Management
- Project creation and lifecycle management
- Multi-language support (source and target languages)
- Project status tracking
- Soft delete with restore capability

### 💼 Job Management
- Translation job creation and management
- Team member assignment (Reviewer, Translator, Arbitrator)
- Job status tracking through multiple stages
- File upload and management
- AI provider integration
- Soft delete functionality

### 📚 Term Base Management
- Term base configuration and management
- Language-specific filtering
- Project association
- File upload support

### 📖 Style Guide Management
- Style guide configuration
- Language-specific filtering
- Project association
- Document management

### 🤖 AI Integration
- Multiple AI provider support
- Model configuration
- Job agent setup
- Custom AI settings

### 📊 LQA (Language Quality Assurance)
- LQA session management
- Segment processing
- Quality assessment
- Error tracking and reporting

### 📁 Document Management
- File upload and storage
- Document categorization
- Job file associations
- Secure file handling

## 🏗️ Architecture

### Project Structure
```
MosAIQ-LQA-backend/
├── apps/
│   ├── authentication/     # JWT authentication
│   ├── clients/           # Client management
│   ├── documents/         # File management
│   ├── jobs/              # Job management
│   ├── languages/         # Language configuration
│   ├── lqa/               # Quality assurance
│   ├── projects/          # Project management
│   ├── style_guide/       # Style guide management
│   ├── term_base/         # Term base management
│   ├── users/             # User management
├── config/                # Django settings and configuration
├── static/                # Static files
├── media/                 # User uploaded files
└── requirements.txt       # Python dependencies
```

### Technology Stack
- **Framework**: Django 4.2+
- **API**: Django REST Framework
- **Database**: PostgreSQL
- **Authentication**: JWT (Simple JWT)
- **Documentation**: Swagger/OpenAPI
- **Task Queue**: Celery
- **Cache**: Redis (optional)

## 🛠️ Installation & Setup

### Prerequisites
- Python 3.12+
- PostgreSQL 12+
- Redis (optional, for Celery)
- Virtual environment

### 1. Clone the Repository
```bash
git clone <repository-url>
cd MosAIQ-LQA-backend
```

### 2. Set Up Virtual Environment
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Environment Configuration
Create a `.env` file in the project root:
```env
DEBUG=True
SECRET_KEY=your-secret-key-here
DATABASE_URL=postgresql://username:password@localhost:5432/mosaiq_lqa
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

### 5. Database Setup
```bash
# Create database
createdb mosaiq_lqa

# Run migrations
python manage.py migrate

# Create superuser
python manage.py createsuperuser
```

### 6. Run the Development Server
```bash
python manage.py runserver 0.0.0.0:8000
```

## 📚 API Documentation

### Base URL
```
http://localhost:8000/api/
```

### Authentication Endpoints

#### Login
```http
POST /api/token/
Content-Type: application/json

{
    "email": "user@example.com",
    "password": "password123"
}
```

#### Refresh Token
```http
POST /api/token/refresh/
Content-Type: application/json

{
    "refresh": "refresh_token_here"
}
```

### User Management

#### Register User
```http
POST /api/users/register/
Authorization: Bearer <token>
Content-Type: application/json

{
    "email": "user@example.com",
    "password": "password123",
    "display_name": "John Doe",
    "role": "translator"
}
```

### Client Management

#### Register Client
```http
POST /api/clients/register/
Authorization: Bearer <token>
Content-Type: application/json

{
    "name": "Client Name",
    "domain": "client.com"
}
```

### Project Management

#### Create Project
```http
POST /api/projects/create/
Authorization: Bearer <token>
Content-Type: application/json

{
    "project_name": "Translation Project",
    "description": "Project description",
    "source_languages": [21],
    "target_languages": [2],
    "status": "active"
}
```

#### List Projects
```http
GET /api/projects/
Authorization: Bearer <token>
```

### Job Management

#### Create Job
```http
POST /api/jobs/create/
Authorization: Bearer <token>
Content-Type: application/json

{
    "name": "Translation Job",
    "project": 1,
    "source_language": 21,
    "target_language": 2,
    "reviewer_id": 115,
    "translator_id": 114,
    "arbitrator_id": 113
}
```

#### Get Job Details
```http
GET /api/jobs/{job_id}/
Authorization: Bearer <token>
```

#### Update Job Team Members
```http
PATCH /api/jobs/{job_id}/
Authorization: Bearer <token>
Content-Type: application/json

{
    "reviewer_id": 114,
    "translator_id": 115
}
```

#### Soft Delete Job
```http
DELETE /api/jobs/{job_id}/
Authorization: Bearer <token>
```

### Term Base Management

#### Create Term Base
```http
POST /api/term-base/create/
Authorization: Bearer <token>
Content-Type: application/json

{
    "name": "Technical Terms",
    "description": "Technical terminology",
    "project": 1,
    "source_language": "en",
    "target_language": "fr",
    "file": <file_upload>
}
```

#### List Term Bases
```http
GET /api/term-base/list/
Authorization: Bearer <token>
```

### Style Guide Management

#### Create Style Guide
```http
POST /api/style-guide/create/
Authorization: Bearer <token>
Content-Type: application/json

{
    "name": "Brand Style Guide",
    "description": "Brand guidelines",
    "project": 1,
    "source_language": "en",
    "target_language": "fr",
    "file": <file_upload>
}
```

#### List Style Guides
```http
GET /api/style-guide/list/
Authorization: Bearer <token>
```

## 🔐 Authentication & Permissions

### User Roles

#### Project Manager (PM)
- Full system access
- Can create clients, projects, and jobs
- Can assign team members
- Can manage all aspects of the system

#### Client
- Can view assigned projects
- Can create users within their client
- Limited to their client's scope

#### Translator
- Can view assigned jobs
- Can update job progress
- Limited to translation tasks

#### Reviewer
- Can review translation work
- Can provide feedback
- Limited to review tasks

#### Admin
- Full system access
- Can manage all users and settings
- System administration capabilities

### Permission System
- Role-based permissions
- Object-level permissions
- Client-scoped access control
- API endpoint protection

## 🗄️ Database Models

### Core Models

#### User (CustomUser)
```python
- email: EmailField (unique)
- display_name: CharField
- role: CharField (choices)
- is_active: BooleanField
- created_at: DateTimeField
- updated_at: DateTimeField
```

#### Client
```python
- name: CharField
- domain: CharField (unique)
- is_active: BooleanField
- created_at: DateTimeField
- updated_at: DateTimeField
```

#### Project
```python
- project_name: CharField
- description: TextField
- source_languages: ManyToManyField
- target_languages: ManyToManyField
- status: CharField
- is_deleted: BooleanField
- deleted_at: DateTimeField
- deleted_by: ForeignKey
```

#### Job
```python
- name: CharField (unique)
- description: TextField
- user: ForeignKey
- project: ForeignKey
- reviewer: ForeignKey (User)
- translator: ForeignKey (User)
- arbitrator: ForeignKey (User)
- source_language: ForeignKey
- target_language: ForeignKey
- status: CharField
- current_step: CharField
- completed_steps: ArrayField
- is_deleted: BooleanField
- deleted_at: DateTimeField
- deleted_by: ForeignKey
```

## 🔧 Configuration

### Django Settings
Key configuration options in `config/settings.py`:

```python
# JWT Settings
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'AUTH_COOKIE': 'refresh_token',
    'AUTH_COOKIE_SECURE': False,  # Set to True in production
    'AUTH_COOKIE_SAMESITE': 'Lax',
    'AUTH_COOKIE_PATH': '/',
}

# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'mosaiq_lqa',
        'USER': 'username',
        'PASSWORD': 'password',
        'HOST': 'localhost',
        'PORT': '5432',
    }
}

# File Upload
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# CORS Settings
CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
```

## 🧪 Testing

### Running Tests
```bash
# Run all tests
python manage.py test

# Run specific app tests
python manage.py test apps.jobs

# Run with coverage
coverage run --source='.' manage.py test
coverage report
```

### API Testing Examples
```bash
# Login and get token
curl -X POST http://localhost:8000/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"email": "pm@test.com", "password": "testpass123"}'

# Create a project
curl -X POST http://localhost:8000/api/projects/create/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"project_name": "Test Project", "source_languages": [21], "target_languages": [2]}'

# Create a job with team members
curl -X POST http://localhost:8000/api/jobs/create/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{"name": "Test Job", "project": 1, "source_language": 21, "target_language": 2, "reviewer_id": 115}'
```

## 🚀 Deployment

### Production Setup
1. Set `DEBUG=False` in settings
2. Configure production database
3. Set up static file serving
4. Configure HTTPS
5. Set up environment variables
6. Configure logging

### Docker Deployment
```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN python manage.py collectstatic --noinput

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
```

## 📝 API Documentation

### Swagger UI
Access the interactive API documentation at:
```
http://localhost:8000/swagger/
```

### OpenAPI Schema
Download the OpenAPI schema at:
```
http://localhost:8000/swagger/?format=openapi
```

## 🔍 Monitoring & Logging

### Logging Configuration
```python
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': 'logs/django.log',
        },
    },
    'loggers': {
        'apps': {
            'handlers': ['file'],
            'level': 'INFO',
            'propagate': True,
        },
    },
}
```

### Health Check
```http
GET /api/health/
```

## 🤝 Contributing

### Development Workflow
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Update documentation
6. Submit a pull request

### Code Style
- Follow PEP 8 guidelines
- Use meaningful variable names
- Add docstrings to functions and classes
- Write comprehensive tests

### Testing Guidelines
- Unit tests for models and serializers
- Integration tests for API endpoints
- Test edge cases and error conditions
- Maintain good test coverage

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

### Common Issues

#### Database Connection
```bash
# Check PostgreSQL status
sudo systemctl status postgresql

# Create database if it doesn't exist
createdb mosaiq_lqa
```

#### Migration Issues
```bash
# Reset migrations (development only)
python manage.py migrate --fake-initial

# Show migration status
python manage.py showmigrations
```

#### Static Files
```bash
# Collect static files
python manage.py collectstatic

# Check static files configuration
python manage.py check --deploy
```

### Getting Help
- Check the API documentation at `/swagger/`
- Review the logs in `logs/django.log`
- Open an issue on GitHub
- Contact the development team

## 🔄 Changelog

### Version 1.0.0
- Initial release
- Core user management
- Project and job management
- Term base and style guide support
- LQA functionality
- JWT authentication
- Role-based permissions

### Recent Updates
- Added team member fields to Job model
- Enhanced soft delete functionality
- Improved API documentation
- Added comprehensive testing
- Updated admin interface


- Documentation: [API Docs](http://localhost:8000/swagger/)

---
**MosAIQ LQA Backend** - Empowering translation quality assurance with AI-driven insights.
