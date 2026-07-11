"""
OpenAI AI Service
Handles integration with OpenAI for style guide processing
"""

import logging
import os
import base64
from pathlib import Path
from typing import Optional, Dict, Any, Union
from django.conf import settings
from django.apps import apps
from apps.lqa.services.prompt_service import PromptService

logger = logging.getLogger(__name__)

# Import OpenAI package
from openai import OpenAI


class OpenAIService:
    """
    Service for interacting with OpenAI API for style guide processing
    """

    def __init__(self):
        self.api_key = getattr(settings, "OPENAI_API_KEY", None)
        if not self.api_key:
            logger.error("OPENAI_API_KEY not found in settings")
            raise ValueError("OPENAI_API_KEY is required for OpenAI integration")

        # Initialize the OpenAI client
        self.client = OpenAI(api_key=self.api_key)

        # Model configuration
        from apps.common.ai_model_config import get_default_model
        self.model = getattr(settings, "OPENAI_MODEL", get_default_model("openai"))

        # Retry configuration
        self.max_retries = getattr(settings, "OPENAI_MAX_RETRIES", 5)
        self.max_delay = getattr(settings, "OPENAI_MAX_DELAY", 60)  # seconds

        # Defer system prompt loading to avoid Django model access during initialization
        self._system_prompt = None
        self._system_prompt_loaded = False

        logger.info(f"OpenAIService initialized with model: {self.model}")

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
            return """You are a specialized linguistic analyst responsible for converting style guides into comprehensive, structured language-specific instructions for LQA models. Your primary objective is to transform style guide content into clear, actionable guidelines that LQA models can follow during translation quality assessment."""

    def _encode_pdf_to_base64(self, pdf_path: Union[str, Path]) -> str:
        """Encode PDF file to base64 string for OpenAI API"""
        try:
            pdf_bytes = self._load_bytes(pdf_path)
            return base64.b64encode(pdf_bytes).decode("utf-8")
        except Exception as e:
            logger.error(f"Error encoding PDF to base64: {str(e)}")
            raise

    def process_style_guide_content(
        self, raw_content: str, file_path: Optional[str] = None
    ) -> Optional[str]:
        """
        Process style guide content using OpenAI API

        Parameters
        ----------
        raw_content : str
            Raw text content from the style guide file
        file_path : str, optional
            Path to the original file (for PDF processing)

        Returns
        -------
        str or None
            Processed content from OpenAI or None if processing failed
        """
        try:
            if not raw_content or not raw_content.strip():
                return None

            messages = [{"role": "system", "content": self.system_prompt}]

            # Handle PDF files with vision capabilities
            if file_path and Path(file_path).suffix.lower() == ".pdf":
                try:
                    # For PDFs, we'll use text extraction + context
                    # OpenAI doesn't directly support PDF, so we use extracted text
                    messages.append(
                        {
                            "role": "user",
                            "content": f"Please analyze the following style guide content and provide comprehensive, structured language-specific instructions:\n\n{raw_content}",
                        }
                    )
                except Exception as e:
                    logger.warning(f"Could not process PDF file {file_path}: {str(e)}")
                    messages.append(
                        {
                            "role": "user",
                            "content": f"Please analyze the following style guide content:\n\n{raw_content}",
                        }
                    )
            else:
                # For text content
                messages.append(
                    {
                        "role": "user",
                        "content": f"Please analyze the following style guide content:\n\n{raw_content}",
                    }
                )

            # Make the API call
            response = self.client.chat.completions.create(
                model=self.model, messages=messages, temperature=0.7, max_tokens=4000
            )

            if response and response.choices:
                result_text = response.choices[0].message.content
                logger.info(
                    f"Successfully processed style guide content with OpenAI. Response length: {len(result_text)} characters"
                )
                return result_text
            else:
                logger.error("No response received from OpenAI")
                return None

        except Exception as e:
            logger.error(f"Error processing content with OpenAI: {str(e)}")
            return None

    def process_pdf_bytes(
        self, pdf_bytes: bytes, prompt: Optional[str] = None
    ) -> Optional[str]:
        """Process a PDF by converting to text and sending to OpenAI with an optional prompt."""
        try:
            # Note: OpenAI doesn't natively support PDF bytes,
            # so we expect the caller to extract text first
            # This method is here for API compatibility
            messages = [{"role": "system", "content": self.system_prompt}]

            if prompt and prompt.strip():
                messages.append({"role": "user", "content": prompt})
            else:
                messages.append(
                    {
                        "role": "user",
                        "content": "Please analyze and summarize this document.",
                    }
                )

            response = self.client.chat.completions.create(
                model=self.model, messages=messages, temperature=0.7, max_tokens=4000
            )

            return (
                response.choices[0].message.content
                if response and response.choices
                else None
            )

        except Exception as e:
            logger.error(f"Error processing PDF bytes with OpenAI: {e}")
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
            Processed content from OpenAI or None if processing failed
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
                    "rate_limit_exceeded",
                    "server_error",
                    "timeout",
                    "service_unavailable",
                    "insufficient_quota",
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

    def openai_summarize(
        self, pdf_path: Union[str, Path], system_instruction: str = None
    ) -> str:
        """
        Convenience method to summarize a PDF document

        Parameters
        ----------
        pdf_path : str or Path
            Path to the PDF file to process
        system_instruction : str, optional
            System instruction to use (defaults to loaded prompt)

        Returns
        -------
        str
            Processed content from OpenAI
        """
        try:
            # Use provided system instruction or fall back to loaded prompt
            system = system_instruction or self.system_prompt

            # Note: Since OpenAI doesn't directly support PDF,
            # we expect the PDF to be pre-processed to text
            # This is a compatibility method

            messages = [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": "Please analyze and summarize this document in detail.",
                },
            ]

            response = self.client.chat.completions.create(
                model=self.model, messages=messages, temperature=0.7, max_tokens=4000
            )

            return (
                response.choices[0].message.content
                if response and response.choices
                else ""
            )

        except Exception as e:
            logger.error(f"Error in openai_summarize: {str(e)}")
            raise
