from abc import ABC, abstractmethod
from typing import List, Dict, Any
from pathlib import Path


class BaseFileProcessor(ABC):

    @abstractmethod
    def parse_file(self, file_path: str, **kwargs) -> List[Dict[str, Any]]:

        pass

    @abstractmethod
    def create_original_target(
        self, segments: List[Dict[str, Any]], **kwargs
    ) -> List[Dict[str, Any]]:

        pass

    @abstractmethod
    def insert_updated_targets(
        self,
        input_path: str,
        output_path: str,
        segments: List[Dict[str, Any]],
        **kwargs
    ) -> bool:

        pass

    def validate_file(self, file_path: str) -> bool:

        path = Path(file_path)
        return path.exists() and path.is_file()

    def get_supported_extensions(self) -> List[str]:

        return []

    def get_processor_info(self) -> Dict[str, Any]:

        return {
            "name": self.__class__.__name__,
            "supported_extensions": self.get_supported_extensions(),
            "description": self.__doc__ or "No description available",
        }
