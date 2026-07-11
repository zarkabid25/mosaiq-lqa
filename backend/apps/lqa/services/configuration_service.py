from typing import Dict, Any, Optional
from django.contrib.auth import get_user_model
from apps.lqa.models import LQAConfiguration
from apps.languages.models import Language

User = get_user_model()


class LQAConfigurationService:
    """Service for managing LQA configurations"""

    @staticmethod
    def create_configuration(
        name: str,
        source_language_id: int,
        target_language_id: int,
        agent1_model: str,
        agent2_model: str,
        created_by: User,
        **kwargs
    ) -> LQAConfiguration:
        """Create a new LQA configuration"""

        # Validate languages exist
        source_language = Language.objects.get(id=source_language_id)
        target_language = Language.objects.get(id=target_language_id)

        # Set default values
        defaults = {
            "agent1_temperature": 1.0,
            "agent1_batch_size": 50,
            "agent2_temperature": 1.0,
            "agent2_batch_size": 50,
            "termbase_enabled": True,
            "termbase_threshold": 85,
            "termbase_min_length": 5,
            "style_guide_enabled": True,
            "exclude_locked": True,
            "exclude_100_percent": True,
            "exclude_repetitions": True,
            "wait_seconds": 10,
        }

        # Update with provided kwargs
        defaults.update(kwargs)

        configuration = LQAConfiguration.objects.create(
            name=name,
            source_language=source_language,
            target_language=target_language,
            agent1_model=agent1_model,
            agent2_model=agent2_model,
            created_by=created_by,
            **defaults
        )

        return configuration

    @staticmethod
    def update_configuration(configuration_id: int, **kwargs) -> LQAConfiguration:
        """Update an existing LQA configuration"""

        configuration = LQAConfiguration.objects.get(id=configuration_id)

        for field, value in kwargs.items():
            if hasattr(configuration, field):
                setattr(configuration, field, value)

        configuration.save()
        return configuration

    @staticmethod
    def get_configuration(configuration_id: int) -> Optional[LQAConfiguration]:
        """Get a configuration by ID"""
        try:
            return LQAConfiguration.objects.get(id=configuration_id)
        except LQAConfiguration.DoesNotExist:
            return None

    @staticmethod
    def list_configurations(user: User = None) -> list[LQAConfiguration]:
        """List all configurations, optionally filtered by user"""
        queryset = LQAConfiguration.objects.all()

        if user:
            queryset = queryset.filter(created_by=user)

        return list(queryset.order_by("-created_at"))

    @staticmethod
    def delete_configuration(configuration_id: int) -> bool:
        """Delete a configuration"""
        try:
            configuration = LQAConfiguration.objects.get(id=configuration_id)
            configuration.delete()
            return True
        except LQAConfiguration.DoesNotExist:
            return False

    @staticmethod
    def get_configuration_as_dict(configuration: LQAConfiguration) -> Dict[str, Any]:
        """Convert configuration to dictionary format for processing"""
        return {
            "id": configuration.id,
            "name": configuration.name,
            "source_language": configuration.source_language.name,
            "target_language": configuration.target_language.name,
            "agent1": {
                "model": configuration.agent1_model,
                "temperature": configuration.agent1_temperature,
                "batch_size": configuration.agent1_batch_size,
                "system_prompt": configuration.agent1_system_prompt,
                "user_prompt": configuration.agent1_user_prompt,
            },
            "agent2": {
                "model": configuration.agent2_model,
                "temperature": configuration.agent2_temperature,
                "batch_size": configuration.agent2_batch_size,
                "system_prompt": configuration.agent2_system_prompt,
                "user_prompt": configuration.agent2_user_prompt,
            },
            "termbase": {
                "enabled": configuration.termbase_enabled,
                "threshold": configuration.termbase_threshold,
                "min_length": configuration.termbase_min_length,
            },
            "style_guide": {
                "enabled": configuration.style_guide_enabled,
                "content": configuration.style_guide_content,
            },
            "filters": {
                "exclude_locked": configuration.exclude_locked,
                "exclude_100_percent": configuration.exclude_100_percent,
                "exclude_repetitions": configuration.exclude_repetitions,
            },
            "processing": {
                "wait_seconds": configuration.wait_seconds,
            },
        }
