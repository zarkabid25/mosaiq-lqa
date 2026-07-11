"""
File processor for extracting text from various document formats.
"""

import os
import docx
import PyPDF2
import logging
import tempfile

from io import BytesIO
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class FileProcessor:
    """
    Processor for extracting text from various file formats.
    """

    def __init__(self):
        self.supported_extensions = [".txt", ".md", ".docx", ".doc", ".pdf"]

    def extract_text_from_file(self, file_path: str) -> Optional[str]:
        """
        Extract text from file based on its extension.

        Parameters
        ----------
        file_path : str
            Path to the file to process

        Returns
        -------
        Optional[str]
            Extracted text content or None if extraction failed
        """
        try:
            if not self.validate_file(file_path):
                return None

            file_ext = Path(file_path).suffix.lower()

            if file_ext == ".pdf":
                return self._extract_text_from_pdf(file_path)
            elif file_ext in (".docx", ".doc"):
                # Prefer converting to PDF first, then reuse PDF extractor
                pdf_path = self._convert_office_path_to_pdf(file_path)
                if pdf_path:
                    try:
                        return self._extract_text_from_pdf(str(pdf_path))
                    finally:
                        try:
                            os.remove(pdf_path)
                        except Exception:
                            pass
                # Fallback to native extractors if conversion not available
                if file_ext == ".docx":
                    return self._extract_text_from_docx(file_path)
                return self._extract_text_from_doc(file_path)
            elif file_ext in [".txt", ".md"]:
                return self._extract_text_from_txt(file_path)
            else:
                logger.error(f"Unsupported file extension: {file_ext}")
                return None

        except Exception as e:
            logger.error(f"Error extracting text from file {file_path}: {str(e)}")
            return None

    def extract_text_from_uploaded_file(self, uploaded_file) -> Optional[str]:
        """
        Extract text from uploaded file object.

        Parameters
        ----------
        uploaded_file : UploadedFile
            Django uploaded file object

        Returns
        -------
        Optional[str]
            Extracted text content or None if extraction failed
        """
        try:
            file_ext = Path(uploaded_file.name).suffix.lower()

            if file_ext == ".pdf":
                return self._extract_text_from_uploaded_pdf(uploaded_file)
            elif file_ext in (".docx", ".doc"):
                # Prefer converting to PDF first, then reuse PDF extractor
                pdf_bytes = self._convert_office_upload_to_pdf_bytes(uploaded_file)
                if pdf_bytes:
                    logger.info(f"Successfully converted {file_ext} to PDF, extracting text from PDF")
                    return self._extract_text_from_uploaded_pdf(BytesIO(pdf_bytes))
                
                # Fallback to native extractors if conversion not available
                # IMPORTANT: Reset file pointer - it was consumed during PDF conversion attempt
                uploaded_file.seek(0)
                logger.info(f"PDF conversion failed, falling back to native {file_ext} extraction")
                
                if file_ext == ".docx":
                    return self._extract_text_from_uploaded_docx(uploaded_file)
                return self._extract_text_from_uploaded_doc(uploaded_file)
            elif file_ext in [".txt", ".md"]:
                return self._extract_text_from_uploaded_txt(uploaded_file)
            else:
                logger.error(f"Unsupported file extension: {file_ext}")
                return None

        except Exception as e:
            logger.error(
                f"Error extracting text from uploaded file {uploaded_file.name}: {str(e)}"
            )
            return None

    def _extract_text_from_pdf(self, file_path: str) -> Optional[str]:
        """Extract text from PDF file"""
        try:
            with open(file_path, "rb") as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text_content = []

                for page in pdf_reader.pages:
                    text_content.append(page.extract_text())

                return "\n".join(text_content)

        except ImportError:
            logger.error(
                "PyPDF2 is not installed. Please install it with: pip install PyPDF2"
            )
            return None
        except Exception as e:
            logger.error(f"Error extracting text from PDF {file_path}: {str(e)}")
            return None

    def _extract_text_from_docx(self, file_path: str) -> Optional[str]:
        """Extract text from DOCX file"""
        try:
            import docx

            doc = docx.Document(file_path)
            text_content = []

            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_content.append(paragraph.text)

            return "\n".join(text_content)

        except ImportError:
            logger.error(
                "python-docx is not installed. Please install it with: pip install python-docx"
            )
            return None
        except Exception as e:
            logger.error(f"Error extracting text from DOCX {file_path}: {str(e)}")
            return None

    def _extract_text_from_doc(self, file_path: str) -> Optional[str]:
        """Extract text from DOC file (legacy format)"""
        try:
            import docx

            # For DOC files, we'll try to convert to DOCX first using python-docx
            # If that fails, we'll use a fallback approach
            doc = docx.Document(file_path)
            text_content = []

            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_content.append(paragraph.text)

            return "\n".join(text_content)

        except ImportError:
            logger.error(
                "python-docx is not installed. Please install it with: pip install python-docx"
            )
            return None
        except Exception as e:
            logger.warning(f"Failed to extract text from DOC {file_path}: {str(e)}")
            # Fallback: try to read as binary and extract text
            try:
                with open(file_path, "rb") as file:
                    content = file.read()
                    # Try to decode as text (this might not work for all DOC files)
                    return content.decode("utf-8", errors="ignore")
            except Exception as fallback_error:
                logger.error(
                    f"Fallback extraction failed for DOC {file_path}: {str(fallback_error)}"
                )
                return None

    def _extract_text_from_txt(self, file_path: str) -> Optional[str]:
        """Extract text from TXT file"""
        try:
            # Try UTF-8 first
            with open(file_path, "r", encoding="utf-8") as file:
                return file.read()
        except UnicodeDecodeError:
            # Try with different encodings
            encodings = ["latin-1", "cp1252", "iso-8859-1"]
            for encoding in encodings:
                try:
                    with open(file_path, "r", encoding=encoding) as file:
                        return file.read()
                except UnicodeDecodeError:
                    continue

            logger.error(f"Failed to decode TXT file {file_path} with any encoding")
            return None
        except Exception as e:
            logger.error(f"Error reading TXT file {file_path}: {str(e)}")
            return None

    def validate_file(self, file_path: str) -> bool:
        """
        Validate if file exists and has supported extension

        Parameters
        ----------
        file_path : str
            Path to the file to validate

        Returns
        -------
        bool
            True if file is valid, False otherwise
        """
        try:
            if not os.path.exists(file_path):
                logger.error(f"File does not exist: {file_path}")
                return False

            file_ext = Path(file_path).suffix.lower()
            if file_ext not in self.supported_extensions:
                logger.error(f"Unsupported file extension: {file_ext}")
                return False

            return True

        except Exception as e:
            logger.error(f"Error validating file {file_path}: {str(e)}")
            return False

    def _extract_text_from_uploaded_pdf(self, uploaded_file) -> Optional[str]:
        """Extract text from uploaded PDF file"""
        try:
            pdf_reader = PyPDF2.PdfReader(uploaded_file)
            text_content = []

            for page in pdf_reader.pages:
                text_content.append(page.extract_text())

            return "\n".join(text_content)

        except ImportError:
            logger.error(
                "PyPDF2 is not installed. Please install it with: pip install PyPDF2"
            )
            return None
        except Exception as e:
            logger.error(
                f"Error extracting text from uploaded PDF {uploaded_file.name}: {str(e)}"
            )
            return None

    def _extract_text_from_uploaded_docx(self, uploaded_file) -> Optional[str]:
        """Extract text from uploaded DOCX file"""
        try:
            # Reset file pointer to start
            uploaded_file.seek(0)
            file_content = uploaded_file.read()
            
            if not file_content:
                logger.error(f"DOCX file {uploaded_file.name} is empty")
                return None
            
            logger.info(f"Reading DOCX file {uploaded_file.name}, size: {len(file_content)} bytes")
            
            doc = docx.Document(BytesIO(file_content))
            text_content = []

            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_content.append(paragraph.text)
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            text_content.append(cell.text.strip())
            
            result = "\n".join(text_content)
            
            if not result.strip():
                logger.warning(f"DOCX file {uploaded_file.name} appears to have no text content")
            else:
                logger.info(f"Successfully extracted {len(result)} characters from DOCX {uploaded_file.name}")
            
            return result

        except ImportError:
            logger.error(
                "python-docx is not installed. Please install it with: pip install python-docx"
            )
            return None
        except Exception as e:
            logger.error(
                f"Error extracting text from uploaded DOCX {uploaded_file.name}: {str(e)}",
                exc_info=True
            )
            return None

    def _extract_text_from_uploaded_doc(self, uploaded_file) -> Optional[str]:
        """Extract text from uploaded DOC file (legacy format)"""
        try:
            # Try to load with python-docx (some DOC files may open if they are actually DOCX)
            text = self._extract_text_from_uploaded_docx(uploaded_file)
            if text and not text.strip().startswith("[DOC file content"):
                return text
        except Exception as e:
            logger.warning(
                f"DOC file extraction failed for {uploaded_file.name}: {e}"
            )
        
        # DOC extraction not supported - return None to indicate failure
        logger.error(
            f"DOC file extraction not supported. File {uploaded_file.name} must be converted to PDF or DOCX first."
        )
        return None

    def _extract_text_from_uploaded_txt(self, uploaded_file) -> Optional[str]:
        """Extract text from uploaded TXT/MD file"""
        try:
            uploaded_file.seek(0)
            try:
                content = uploaded_file.read().decode("utf-8")
                return content
            except UnicodeDecodeError:
                # Try with different encoding
                uploaded_file.seek(0)
                content = uploaded_file.read().decode("latin-1")
                return content

        except Exception as e:
            logger.error(
                f"Error reading uploaded text file {uploaded_file.name}: {str(e)}"
            )
            return None

    def _convert_office_upload_to_pdf_bytes(self, uploaded_file) -> Optional[bytes]:
        """Convert a DOC/DOCX uploaded file to PDF bytes using docx2pdf if available."""
        try:
            from docx2pdf import convert  # type: ignore
        except ImportError as import_err:
            logger.warning(
                f"docx2pdf not available; skipping conversion to PDF for uploaded Office file: {import_err}"
            )
            return None
        except Exception as e:
            logger.warning(
                f"Error importing docx2pdf: {e}"
            )
            return None

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                src_ext = Path(uploaded_file.name).suffix.lower()
                if src_ext not in (".docx", ".doc"):
                    logger.warning(f"File extension {src_ext} not supported for PDF conversion")
                    return None
                
                src_path = Path(tmpdir) / f"input{src_ext}"
                pdf_path = Path(tmpdir) / "input.pdf"
                
                # Reset file pointer and write uploaded file to temp location
                uploaded_file.seek(0)
                try:
                    with open(src_path, "wb") as f:
                        file_content = uploaded_file.read()
                        if not file_content:
                            logger.error("Uploaded file is empty")
                            return None
                        f.write(file_content)
                except Exception as write_err:
                    logger.error(f"Error writing uploaded file to temp location: {write_err}")
                    return None
                
                # Convert to PDF
                try:
                    logger.info(f"Attempting to convert {src_ext} file to PDF using docx2pdf")
                    convert(str(src_path), str(pdf_path))
                    logger.info(f"Conversion completed, checking if PDF exists at {pdf_path}")
                except Exception as conv_err:
                    logger.error(
                        f"docx2pdf conversion failed for {uploaded_file.name}: {conv_err}",
                        exc_info=True
                    )
                    return None
                
                # Check if PDF was created
                if not pdf_path.exists():
                    logger.error(f"PDF file was not created at {pdf_path} after conversion")
                    return None
                
                # Read PDF bytes
                try:
                    with open(pdf_path, "rb") as pf:
                        pdf_bytes = pf.read()
                        if not pdf_bytes:
                            logger.error("Converted PDF file is empty")
                            return None
                        logger.info(f"Successfully converted {uploaded_file.name} to PDF ({len(pdf_bytes)} bytes)")
                        return pdf_bytes
                except Exception as read_err:
                    logger.error(f"Error reading converted PDF file: {read_err}")
                    return None
        except Exception as e:
            logger.error(
                f"Error converting uploaded Office file {uploaded_file.name} to PDF: {e}",
                exc_info=True
            )
            return None

    def _convert_office_path_to_pdf(self, file_path: str) -> Optional[str]:
        """Convert a DOC/DOCX file path to a temporary PDF file path using docx2pdf if available."""
        try:
            from docx2pdf import convert  # type: ignore
        except Exception:
            logger.info(
                "docx2pdf not available; skipping conversion to PDF for Office file path"
            )
            return None

        try:
            ext = Path(file_path).suffix.lower()
            if ext not in (".docx", ".doc"):
                return None
            tmpdir = tempfile.mkdtemp()
            pdf_path = Path(tmpdir) / "input.pdf"
            try:
                convert(file_path, str(pdf_path))
            except Exception as conv_err:
                logger.error(f"docx2pdf conversion failed: {conv_err}")
                return None
            if not pdf_path.exists():
                return None
            return str(pdf_path)
        except Exception as e:
            logger.error(f"Error converting Office file to PDF: {e}")
            return None
