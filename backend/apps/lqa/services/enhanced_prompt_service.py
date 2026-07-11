"""
Enhanced Prompt Service
Advanced prompt management with term base integration and templating
"""

import logging
import json
from typing import Dict, List, Any, Optional
from django.core.cache import cache
from django.template import Template, Context
from django.utils.safestring import mark_safe

from apps.lqa.models import Prompt, PromptHistory
from apps.lqa.services.prompt_service import PromptService

logger = logging.getLogger(__name__)


class EnhancedPromptService:
    """
    Enhanced service for managing prompts with term base integration
    """

    CACHE_PREFIX = "enhanced_prompt_"
    CACHE_TIMEOUT = 3600  # 1 hour

    def __init__(self):
        self.base_prompt_service = PromptService()

    def format_lqa_prompt_with_term_base(
        self,
        prompt_name: str,
        source_text: str,
        target_text: str,
        source_lang: str,
        target_lang: str,
        style_guide: str = "",
        term_base_context: str = "",
        translation_memory_context: str = "",
        agent_type: str = "agent1",
        additional_context: Dict[str, Any] = None,
    ) -> Dict[str, str]:
        """
        Format LQA prompt with term base context and additional variables

        Args:
            prompt_name: Name of the prompt template
            source_text: Source language text
            target_text: Target language text
            source_lang: Source language code
            target_lang: Target language code
            style_guide: Style guide content
            term_base_context: Term base matches context
            translation_memory_context: Pre-filtered Translation Memory rows
                whose source appears in the file. Use the prompt placeholder
                ``{{ translation_memory_context }}`` to surface it; instruct
                the model to keep the listed translations consistent.
            agent_type: Type of agent (agent1, agent2)
            additional_context: Additional context variables

        Returns:
            Dictionary with system and user prompts
        """
        try:
            # Get base prompt
            base_prompt = self.base_prompt_service.load_prompt(prompt_name)

            if not base_prompt:
                logger.warning(f"Prompt '{prompt_name}' not found")
                return self._get_fallback_prompt(agent_type)

            # Prepare context variables
            context_vars = {
                "source_text": source_text,
                "target_text": target_text,
                "source_lang": source_lang,
                "target_lang": target_lang,
                "style_guide": style_guide or "No style guide provided.",
                "term_base_context": term_base_context or "No term base matches found.",
                "translation_memory_context": (
                    translation_memory_context
                    or "No translation memory matches found."
                ),
                "agent_type": agent_type,
                "source_lang_name": self._get_language_name(source_lang),
                "target_lang_name": self._get_language_name(target_lang),
            }

            # Add additional context
            if additional_context:
                context_vars.update(additional_context)

            # Format system prompt
            system_prompt = self._format_system_prompt(base_prompt, context_vars)

            # Format user prompt
            user_prompt = self._format_user_prompt(base_prompt, context_vars)

            return {
                "system": system_prompt,
                "user": user_prompt,
                "context_vars": context_vars,
            }

        except Exception as e:
            logger.error(f"Error formatting prompt '{prompt_name}': {str(e)}")
            return self._get_fallback_prompt(agent_type)

    def format_agent_1_prompt_enhanced(
        self,
        source_text: str,
        target_text: str,
        source_lang: str,
        target_lang: str,
        style_guide: str = "",
        term_base_context: str = "",
        translation_memory_context: str = "",
        additional_context: Dict[str, Any] = None,
    ) -> Dict[str, str]:
        """
        Format enhanced prompt for Agent 1 (Initial LQA)
        """
        return self.format_lqa_prompt_with_term_base(
            prompt_name="system_agent_1",
            source_text=source_text,
            target_text=target_text,
            source_lang=source_lang,
            target_lang=target_lang,
            style_guide=style_guide,
            term_base_context=term_base_context,
            translation_memory_context=translation_memory_context,
            agent_type="agent1",
            additional_context=additional_context,
        )

    def format_agent_2_prompt_enhanced(
        self,
        source_text: str,
        target_text: str,
        agent_1_response: str,
        source_lang: str,
        target_lang: str,
        style_guide: str = "",
        term_base_context: str = "",
        translation_memory_context: str = "",
        additional_context: Dict[str, Any] = None,
    ) -> Dict[str, str]:
        """
        Format enhanced prompt for Agent 2 (Review)
        """
        additional_context = additional_context or {}
        additional_context["agent_1_response"] = agent_1_response

        return self.format_lqa_prompt_with_term_base(
            prompt_name="system_agent_2",
            source_text=source_text,
            target_text=target_text,
            source_lang=source_lang,
            target_lang=target_lang,
            style_guide=style_guide,
            term_base_context=term_base_context,
            translation_memory_context=translation_memory_context,
            agent_type="agent2",
            additional_context=additional_context,
        )

    def format_term_base_context(
        self,
        term_matches: List[Dict[str, Any]],
        include_scores: bool = True,
        include_types: bool = True,
    ) -> str:
        """
        Format term base matches as context for prompts

        Args:
            term_matches: List of term match dictionaries
            include_scores: Whether to include match scores
            include_types: Whether to include match types

        Returns:
            Formatted term base context string
        """
        if not term_matches:
            return "No term base matches found for this segment."

        context_lines = ["Term Base Matches:"]

        for match in term_matches:
            line_parts = []

            # Source and target terms
            line_parts.append(
                f"'{match.get('source_term', '')}' → '{match.get('target_term', '')}'"
            )

            # Score
            if include_scores and "score" in match:
                line_parts.append(f"(Score: {match['score']}%)")

            # Type
            if include_types and "match_type" in match:
                line_parts.append(f"(Type: {match['match_type']})")

            context_lines.append(f"- {' '.join(line_parts)}")

        return "\n".join(context_lines)

    def format_style_guide_context(
        self, style_guide_content: str, max_length: int = 1000
    ) -> str:
        """
        Format style guide content for prompts

        Args:
            style_guide_content: Raw style guide content
            max_length: Maximum length for the context

        Returns:
            Formatted style guide context
        """
        if not style_guide_content:
            return "No style guide provided."

        # Truncate if too long
        if len(style_guide_content) > max_length:
            style_guide_content = style_guide_content[:max_length] + "..."

        return f"Style Guide:\n{style_guide_content}"

    def _format_system_prompt(
        self, base_prompt: str, context_vars: Dict[str, Any]
    ) -> str:
        """Format system prompt with context variables"""
        try:
            # Create template and context
            template = Template(base_prompt)
            context = Context(context_vars)

            # Render template
            formatted_prompt = template.render(context)

            # Add term base context if available
            if context_vars.get("term_base_context"):
                formatted_prompt += f"\n\n{context_vars['term_base_context']}"

            return formatted_prompt

        except Exception as e:
            logger.error(f"Error formatting system prompt: {str(e)}")
            return base_prompt

    def _format_user_prompt(
        self, base_prompt: str, context_vars: Dict[str, Any]
    ) -> str:
        """Format user prompt with context variables"""
        try:
            # Create template and context
            template = Template(base_prompt)
            context = Context(context_vars)

            # Render template
            return template.render(context)

        except Exception as e:
            logger.error(f"Error formatting user prompt: {str(e)}")
            return base_prompt

    def _get_language_name(self, lang_code: str) -> str:
        """Get language name from language code"""
        language_names = {
            "en": "English",
            "es": "Spanish",
            "fr": "French",
            "de": "German",
            "it": "Italian",
            "pt": "Portuguese",
            "ru": "Russian",
            "zh": "Chinese",
            "ja": "Japanese",
            "ko": "Korean",
            "ar": "Arabic",
            "hi": "Hindi",
            "nl": "Dutch",
            "sv": "Swedish",
            "da": "Danish",
            "no": "Norwegian",
            "fi": "Finnish",
            "pl": "Polish",
            "tr": "Turkish",
            "he": "Hebrew",
        }

        return language_names.get(lang_code, lang_code.upper())

    def _get_fallback_prompt(self, agent_type: str) -> Dict[str, str]:
        """Get fallback prompt when template is not found"""
        if agent_type == "agent1":
            return {
                "system": "You are an AI assistant performing Language Quality Assessment (LQA). Analyze the translation for errors and provide corrections.",
                "user": "Please analyze the following translation:\nSource: {{ source_text }}\nTarget: {{ target_text }}",
            }
        else:  # agent2
            return {
                "system": "You are an AI reviewer performing a second review of Language Quality Assessment (LQA) results.",
                "user": "Please review the following LQA result:\nSource: {{ source_text }}\nTarget: {{ target_text }}\nAgent 1 Response: {{ agent_1_response }}",
            }

    def create_custom_prompt(
        self,
        name: str,
        title: str,
        content: str,
        prompt_type: str = "system",
        category: str = "lqa",
        description: str = "",
        created_by=None,
    ) -> Optional[Prompt]:
        """
        Create a custom prompt in the database

        Args:
            name: Unique name for the prompt
            title: Human-readable title
            content: Prompt content
            prompt_type: Type of prompt (system, user)
            category: Category of prompt
            description: Description of the prompt
            created_by: User who created the prompt

        Returns:
            Created Prompt instance or None if failed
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
                is_active=True,
            )

            # Clear cache
            cache_key = f"{self.CACHE_PREFIX}{name}"
            cache.delete(cache_key)

            logger.info(f"Created custom prompt: {name}")
            return prompt

        except Exception as e:
            logger.error(f"Error creating custom prompt: {str(e)}")
            return None

    def update_prompt(self, prompt_name: str, content: str, updated_by=None) -> bool:
        """
        Update an existing prompt

        Args:
            prompt_name: Name of the prompt to update
            content: New prompt content
            updated_by: User who updated the prompt

        Returns:
            True if update was successful
        """
        try:
            prompt = Prompt.objects.filter(name=prompt_name).first()

            if not prompt:
                logger.error(f"Prompt '{prompt_name}' not found")
                return False

            # Create history entry
            PromptHistory.objects.create(
                prompt=prompt, content=prompt.content, updated_by=prompt.updated_by
            )

            # Update prompt
            prompt.content = content
            prompt.updated_by = updated_by
            prompt.save()

            # Clear cache
            cache_key = f"{self.CACHE_PREFIX}{prompt_name}"
            cache.delete(cache_key)

            logger.info(f"Updated prompt: {prompt_name}")
            return True

        except Exception as e:
            logger.error(f"Error updating prompt: {str(e)}")
            return False

    def get_prompt_variables(self, prompt_name: str) -> List[str]:
        """
        Extract template variables from a prompt

        Args:
            prompt_name: Name of the prompt

        Returns:
            List of variable names found in the prompt
        """
        try:
            prompt_content = self.base_prompt_service.load_prompt(prompt_name)

            if not prompt_content:
                return []

            # Extract variables using regex
            import re

            variables = re.findall(r"\{\{\s*(\w+)\s*\}\}", prompt_content)

            return list(set(variables))  # Remove duplicates

        except Exception as e:
            logger.error(f"Error extracting variables from prompt: {str(e)}")
            return []
