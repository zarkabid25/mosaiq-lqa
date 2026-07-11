"""
Google Gemini AI Service
Handles integration with Google Gemini AI for style guide processing using the new google-genai package
"""

import logging
import os
import json
from pathlib import Path
from typing import Optional, Dict, Any, Union
from django.conf import settings
from django.apps import apps
from apps.lqa.services.prompt_service import PromptService

logger = logging.getLogger(__name__)

# Import the new Google Gemini AI package
from google import genai
from google.genai import types


class GeminiAIService:
    """
    Service for interacting with Google Gemini AI using the new google-genai package
    """

    def __init__(self):
        self.api_key = getattr(settings, "GEMINI_API_KEY", None)
        if not self.api_key:
            logger.error("GEMINI_API_KEY not found in settings")
            raise ValueError("GEMINI_API_KEY is required for Gemini AI integration")

        # Initialize the Gemini client
        self.client = genai.Client(api_key=self.api_key)

        # Model configuration
        from apps.common.ai_model_config import get_default_model
        self.model = getattr(settings, "GEMINI_MODEL", get_default_model("google"))

        # Retry configuration
        self.max_retries = getattr(settings, "GEMINI_MAX_RETRIES", 5)
        self.max_delay = getattr(settings, "GEMINI_MAX_DELAY", 60)  # seconds

        # Defer system prompt loading to avoid Django model access during initialization
        self._system_prompt = None
        self._system_prompt_loaded = False

        logger.info(f"GeminiAIService initialized with model: {self.model}")

    def _load_bytes(self, path: Union[str, os.PathLike, Path]) -> bytes:
        """Load bytes from a file path"""
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"File not found: {p}")
        return p.read_bytes()

    def _is_django_ready(self) -> bool:
        """Check if Django is properly initialized and ready"""
        try:

            return apps.is_installed("django.contrib.contenttypes")
        except Exception:
            return False

    @property
    def system_prompt(self) -> str:
        """Lazy load system prompt to avoid Django model access during initialization"""
        if not self._system_prompt_loaded:
            try:
                # Only try to load from Django if it's ready
                if self._is_django_ready():
                    self._system_prompt = self._load_system_prompt()
                else:
                    logger.warning("Django not ready, using fallback prompt")
                    self._system_prompt = """You are a specialized linguistic analyst responsible for converting style guides into comprehensive, structured language-specific instructions for LQA models. Your primary objective is to transform style guide content into clear, actionable guidelines that LQA models can follow during translation quality assessment."""

                self._system_prompt_loaded = True
            except Exception as e:
                logger.error(f"Error loading system prompt: {str(e)}")
                # Use fallback prompt
                self._system_prompt = """You are a specialized linguistic analyst responsible for converting style guides into comprehensive, structured language-specific instructions for LQA models. Your primary objective is to transform style guide content into clear, actionable guidelines that LQA models can follow during translation quality assessment."""
                self._system_prompt_loaded = True
        return self._system_prompt

    def _load_system_prompt(self) -> str:
        """Load the system prompt from the file using PromptService"""
        try:
            # Use the PromptService to load the system prompt
            system_prompt = PromptService.load_prompt("system_sg_summary")

            if system_prompt:
                logger.info("Successfully loaded system prompt from file")
                return system_prompt
            else:
                logger.warning("Failed to load system prompt from file, using fallback")
                # Fallback prompt
                return """You are a specialized linguistic analyst responsible for converting style guides into comprehensive, structured language-specific instructions for LQA models. Your primary objective is to transform style guide content into clear, actionable guidelines that LQA models can follow during translation quality assessment."""

        except ImportError as e:
            logger.warning(
                f"PromptService not available: {str(e)}, using fallback prompt"
            )
            # Fallback prompt when PromptService is not available
            return """You are a specialized linguistic analyst responsible for converting style guides into comprehensive, structured language-specific instructions for LQA models. Your primary objective is to transform style guide content into clear, actionable guidelines that LQA models can follow during translation quality assessment."""
        except Exception as e:
            logger.error(f"Error loading system prompt: {str(e)}")
            # Fallback prompt
            return """You are a specialized linguistic analyst responsible for converting style guide content into comprehensive, structured language-specific instructions for LQA models. Your primary objective is to transform style guide content into clear, actionable guidelines that LQA models can follow during translation quality assessment."""

    def process_style_guide_content(
        self, raw_content: str, file_path: Optional[str] = None
    ) -> Optional[str]:
        """
        Process style guide content using the new Google Gemini AI package

        Parameters
        ----------
        raw_content : str
            Raw text content from the style guide file
        file_path : str, optional
            Path to the original file (for PDF processing)

        Returns
        -------
        str or None
            Processed content from Gemini AI or None if processing failed
        """
        try:
            if not raw_content or not raw_content.strip():
                return None

            # Prefer sending PDF bytes when available; otherwise send text only
            parts = []
            if file_path and Path(file_path).suffix.lower() == ".pdf":
                try:
                    file_data = self._load_bytes(file_path)
                    parts.append(
                        types.Part.from_bytes(
                            mime_type="application/pdf", data=file_data
                        )
                    )
                except Exception as e:
                    logger.warning(f"Could not load PDF file {file_path}: {str(e)}")

            # Only add text when there is meaningful content
            if raw_content and raw_content.strip():
                parts.append(types.Part.from_text(text=raw_content))

            contents = types.Content(role="user", parts=parts)

            # Configure the generation
            config = types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(
                    thinking_budget=-1
                ),  # let model choose
                system_instruction=self.system_prompt,
            )

            # Make the API call
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )

            if response and response.text:
                logger.info(
                    f"Successfully processed style guide content with Gemini AI. Response length: {len(response.text)} characters"
                )
                return response.text
            else:
                logger.error("No response text received from Gemini AI")
                return None

        except Exception as e:
            logger.error(f"Error processing content with Gemini AI: {str(e)}")
            return None

    def process_pdf_bytes(
        self, pdf_bytes: bytes, prompt: Optional[str] = None
    ) -> Optional[str]:
        """Process a PDF by sending raw bytes to Gemini along with an optional prompt."""
        try:
            parts = [types.Part.from_bytes(mime_type="application/pdf", data=pdf_bytes)]
            if prompt and prompt.strip():
                parts.append(types.Part.from_text(text=prompt))

            contents = types.Content(role="user", parts=parts)
            config = types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_budget=-1),
                system_instruction=self.system_prompt,
            )
            resp = self.client.models.generate_content(
                model=self.model, contents=contents, config=config
            )
            return resp.text if resp and getattr(resp, "text", None) else None
        except Exception as e:
            logger.error(f"Error processing PDF bytes with Gemini: {e}")
            return None

    def process_pdf_bytes_with_retry(
        self,
        pdf_bytes: bytes,
        prompt: Optional[str] = None,
        max_retries: int = None,
    ) -> Optional[str]:
        import time

        if max_retries is None:
            max_retries = self.max_retries
        for attempt in range(max_retries):
            try:
                resp = self.process_pdf_bytes(pdf_bytes, prompt)
                if resp:
                    return resp
                logger.warning(
                    f"PDF attempt {attempt + 1} returned empty response, retrying..."
                )
            except Exception as e:
                msg = str(e)
                logger.error(f"PDF attempt {attempt + 1} failed: {msg}")
            # Backoff with cap
            delay = min(2**attempt, self.max_delay)
            if attempt < max_retries - 1:
                time.sleep(delay)
        return None

    def process_style_guide_content_with_retry(
        self, raw_content: str, file_path: Optional[str] = None, max_retries: int = None
    ) -> Optional[str]:
        """
        Process style guide content with retry mechanism

        Parameters
        ----------
        raw_content : str
            Raw text content from the style guide file
        file_path : str, optional
            Path to the original file (for PDF processing)
        max_retries : int
            Maximum number of retry attempts

        Returns
        -------
        str or None
            Processed content from Gemini AI or None if processing failed
        """
        import time

        # Use instance default if not provided
        if max_retries is None:
            max_retries = self.max_retries

        for attempt in range(max_retries):
            try:
                result = self.process_style_guide_content(raw_content, file_path)

                if result:
                    # Success case
                    return result
                else:
                    logger.warning(f"Attempt {attempt + 1} failed, retrying...")

            except Exception as e:
                error_msg = str(e)
                logger.error(f"Attempt {attempt + 1} failed with error: {error_msg}")

                # Check for retryable errors
                retryable_errors = [
                    "SERVICE_OVERLOADED",
                    "RATE_LIMITED",
                    "SERVER_ERROR",
                    "quota exceeded",
                    "rate limit",
                    "overloaded",
                    "temporarily unavailable",
                ]

                if any(
                    retryable in error_msg.lower() for retryable in retryable_errors
                ):
                    if attempt < max_retries - 1:
                        delay = min(2**attempt, self.max_delay)
                        logger.info(
                            f"Retryable error detected. Waiting {delay} seconds before retry..."
                        )
                        time.sleep(delay)
                        continue
                    else:
                        logger.error(
                            f"All {max_retries} attempts failed for retryable error"
                        )
                        return None
                else:
                    logger.error(f"Non-retryable error: {error_msg}")
                    return None

        return None

    def gemini_summarize(
        self, pdf_path: Union[str, Path], system_instruction: str = None
    ) -> str:
        """
        Convenience method that matches the format provided by the user

        Parameters
        ----------
        pdf_path : str or Path
            Path to the PDF file to process
        system_instruction : str, optional
            System instruction to use (defaults to loaded prompt)

        Returns
        -------
        str
            Processed content from Gemini AI
        """
        try:
            # Use provided system instruction or fall back to loaded prompt
            system = system_instruction or self.system_prompt

            # Load the PDF file
            file_data = self._load_bytes(pdf_path)

            # Create content with PDF and text
            contents = types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(
                        mime_type="application/pdf",
                        data=file_data,
                    ),
                    types.Part.from_text(text="Here is the PDF to analyze"),
                ],
            )

            # Configure the generation
            config = types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(
                    thinking_budget=-1
                ),  # let model choose
                system_instruction=system,
            )

            # Make the API call
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )

            return response.text

        except Exception as e:
            logger.error(f"Error in gemini_summarize: {str(e)}")
            raise
