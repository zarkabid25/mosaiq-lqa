"""
Prompt Service
Handles loading and managing prompts from the database
"""

import logging
from typing import Optional, Dict, Any
from django.core.cache import cache
from apps.lqa.models import Prompt, PromptHistory

logger = logging.getLogger(__name__)


class PromptService:
    """
    Service for managing prompts from the database
    """

    CACHE_PREFIX = "prompt_"
    CACHE_TIMEOUT = 3600  # 1 hour

    @classmethod
    def load_prompt(cls, prompt_name: str) -> Optional[str]:
        """
        Load a prompt from the database by name

        Parameters
        ----------
        prompt_name : str
            Name of the prompt to load

        Returns
        -------
        str or None
            The prompt content or None if not found
        """
        try:
            # Try to get from cache first
            cache_key = f"{cls.CACHE_PREFIX}{prompt_name}"
            cached_prompt = cache.get(cache_key)

            if cached_prompt:
                logger.debug(f"Loaded prompt '{prompt_name}' from cache")
                return cached_prompt

            # Get from database
            prompt = Prompt.objects.filter(
                name=prompt_name, is_active=True, is_deleted=False
            ).first()

            if not prompt:
                logger.warning(f"Prompt '{prompt_name}' not found in database")
                return None

            # Cache the prompt
            cache.set(cache_key, prompt.content, cls.CACHE_TIMEOUT)

            logger.info(f"Loaded prompt '{prompt_name}' from database")
            return prompt.content

        except Exception as e:
            logger.error(f"Error loading prompt '{prompt_name}': {str(e)}")
            return None

    @classmethod
    def get_prompt_object(cls, prompt_name: str) -> Optional[Prompt]:
        """
        Get the full prompt object from the database

        Parameters
        ----------
        prompt_name : str
            Name of the prompt to load

        Returns
        -------
        Prompt or None
            The prompt object or None if not found
        """
        try:
            return Prompt.objects.filter(
                name=prompt_name, is_active=True, is_deleted=False
            ).first()
        except Exception as e:
            logger.error(f"Error getting prompt object '{prompt_name}': {str(e)}")
            return None

    @classmethod
    def get_prompts_by_category(cls, category: str) -> list:
        """
        Get all active prompts for a specific category

        Parameters
        ----------
        category : str
            Category of prompts to retrieve

        Returns
        -------
        list
            List of prompt objects
        """
        try:
            return list(
                Prompt.objects.filter(
                    category=category, is_active=True, is_deleted=False
                ).order_by("name")
            )
        except Exception as e:
            logger.error(f"Error getting prompts for category '{category}': {str(e)}")
            return []

    @classmethod
    def get_prompts_by_type(cls, prompt_type: str) -> list:
        """
        Get all active prompts of a specific type

        Parameters
        ----------
        prompt_type : str
            Type of prompts to retrieve ('system' or 'user')

        Returns
        -------
        list
            List of prompt objects
        """
        try:
            return list(
                Prompt.objects.filter(
                    prompt_type=prompt_type, is_active=True, is_deleted=False
                ).order_by("name")
            )
        except Exception as e:
            logger.error(f"Error getting prompts for type '{prompt_type}': {str(e)}")
            return []

    @classmethod
    def create_prompt(
        cls,
        name: str,
        title: str,
        content: str,
        prompt_type: str = "system",
        category: str = "general",
        description: str = None,
        created_by=None,
    ) -> Optional[Prompt]:
        """
        Create a new prompt

        Parameters
        ----------
        name : str
            Unique name for the prompt
        title : str
            Human-readable title
        content : str
            The prompt content
        prompt_type : str
            Type of prompt ('system' or 'user')
        category : str
            Category of the prompt
        description : str
            Description of what the prompt does
        created_by : User
            User creating the prompt

        Returns
        -------
        Prompt or None
            The created prompt object or None if failed
        """
        try:
            prompt = Prompt.objects.create(
                name=name,
                title=title,
                content=content,
                prompt_type=prompt_type,
                category=category,
                description=description,
                created_by=created_by,
            )

            # Clear cache for this prompt
            cache_key = f"{cls.CACHE_PREFIX}{name}"
            cache.delete(cache_key)

            logger.info(f"Created prompt '{name}' (ID: {prompt.id})")
            return prompt

        except Exception as e:
            logger.error(f"Error creating prompt '{name}': {str(e)}")
            return None

    @classmethod
    def update_prompt(
        cls, prompt_name: str, content: str, updated_by=None, change_reason: str = None
    ) -> bool:
        """
        Update an existing prompt

        Parameters
        ----------
        prompt_name : str
            Name of the prompt to update
        content : str
            New content for the prompt
        updated_by : User
            User updating the prompt
        change_reason : str
            Reason for the change

        Returns
        -------
        bool
            True if successful, False otherwise
        """
        try:
            prompt = Prompt.objects.filter(
                name=prompt_name, is_active=True, is_deleted=False
            ).first()

            if not prompt:
                logger.error(f"Prompt '{prompt_name}' not found for update")
                return False

            # Store current version in history
            PromptHistory.objects.create(
                prompt=prompt,
                version=1,  # Default version since we removed version field
                content=prompt.content,
                changed_by=updated_by,
                change_reason=change_reason or "Updated via admin interface",
            )

            # Update the prompt
            prompt.content = content
            prompt.updated_by = updated_by
            prompt.save()

            # Clear cache for this prompt
            cache_key = f"{cls.CACHE_PREFIX}{prompt_name}"
            cache.delete(cache_key)

            logger.info(f"Updated prompt '{prompt_name}'")
            return True

        except Exception as e:
            logger.error(f"Error updating prompt '{prompt_name}': {str(e)}")
            return False

    @classmethod
    def clear_cache(cls, prompt_name: str = None):
        """
        Clear prompt cache

        Parameters
        ----------
        prompt_name : str
            Specific prompt to clear cache for, or None to clear all
        """
        try:
            if prompt_name:
                cache_key = f"{cls.CACHE_PREFIX}{prompt_name}"
                cache.delete(cache_key)
                logger.info(f"Cleared cache for prompt '{prompt_name}'")
            else:
                # django-redis supports pattern-based deletion; this clears every
                # key under the prompt_ prefix regardless of current DB state.
                try:
                    deleted = cache.delete_pattern(f"{cls.CACHE_PREFIX}*")
                    logger.info(f"Cleared {deleted} prompt cache keys via delete_pattern")
                except AttributeError:
                    prompt_names = Prompt.objects.filter(
                        is_deleted=False
                    ).values_list("name", flat=True)
                    for name in prompt_names:
                        cache.delete(f"{cls.CACHE_PREFIX}{name}")
                    logger.info(
                        f"Cleared cache for {len(prompt_names)} prompts (fallback)"
                    )

        except Exception as e:
            logger.error(f"Error clearing prompt cache: {str(e)}")

    @classmethod
    def get_prompt_history(cls, prompt_name: str) -> list:
        """
        Get version history for a prompt

        Parameters
        ----------
        prompt_name : str
            Name of the prompt

        Returns
        -------
        list
            List of history entries
        """
        try:
            prompt = Prompt.objects.filter(name=prompt_name).first()
            if not prompt:
                return []

            return list(
                PromptHistory.objects.filter(prompt=prompt).order_by("-version")
            )

        except Exception as e:
            logger.error(f"Error getting history for prompt '{prompt_name}': {str(e)}")
            return []
