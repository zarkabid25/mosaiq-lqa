from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import json
import re


class BaseLLMProvider(ABC):

    @abstractmethod
    async def process_batch(
        self, prompts: List[Dict[str, str]], config: Dict[str, Any]
    ) -> List[Dict[str, Any]]:

        pass

    @abstractmethod
    def extract_json_response(self, response_text: str) -> Dict[str, Any]:

        pass

    def validate_config(self, config: Dict[str, Any]) -> bool:

        required_fields = ["model", "api_key", "temperature"]
        return all(field in config for field in required_fields)

    def get_provider_info(self) -> Dict[str, Any]:

        return {
            "name": self.__class__.__name__,
            "description": self.__doc__ or "No description available",
        }

    def extract_json_from_text(self, text: str) -> Dict[str, Any]:

        json_match = re.search(r"\{.*\}", text, re.DOTALL)
        if not json_match:
            raise ValueError("No JSON found in response")

        json_str = json_match.group(0)

        # Fix common JSON issues
        json_str = self._fix_json_issues(json_str)

        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"Unable to parse JSON: {e}")

    def _fix_json_issues(self, json_str: str) -> str:

        json_str = re.sub(r"(\w)\\'(\w)", r"\1'\2", json_str)

        # Fix invalid escape sequences
        json_str = re.sub(r"\\([^\"\\nrtbfux/])", r"\1", json_str)

        # Fix double-escaped quotes
        json_str = re.sub(r'\\\\"', r"\"", json_str)

        # Fix unescaped newlines in string values
        json_str = self._fix_newlines_in_strings(json_str)

        return json_str

    def _fix_newlines_in_strings(self, json_str: str) -> str:

        return json_str.replace("\n", "\\n").replace("\r", "\\r")

    def fallback_extraction(self, json_str: str) -> Dict[str, Any]:
        result = {}

        # Try to extract key-value pairs
        pattern = r'"([^"]+)"\s*:\s*"([^"]*)"'
        matches = re.findall(pattern, json_str)

        for key, value in matches:
            result[key] = value

        return result
