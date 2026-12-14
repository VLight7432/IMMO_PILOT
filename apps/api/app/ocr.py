from __future__ import annotations

from collections.abc import Callable
import os
import subprocess
from io import BytesIO
from typing import Protocol


class OCRAdapter(Protocol):
    """Application boundary for an explicitly approved local OCR engine."""

    def extract_text(self, content: bytes, filename: str) -> str:
        """Return extracted text without starting external processes."""


class OCRAdapterError(RuntimeError):
    """Raised when a configured OCR adapter cannot process a document."""


class LocalOCRAdapter:
    """Adapt a trusted in-process OCR implementation to :class:`OCRAdapter`."""

    def __init__(self, extractor: Callable[[bytes, str], str]):
        self._extractor = extractor

    def extract_text(self, content: bytes, filename: str) -> str:
        try:
            text = self._extractor(content, filename)
        except Exception as error:
            raise OCRAdapterError("Le moteur OCR local a échoué.") from error
        if not isinstance(text, str):
            raise OCRAdapterError("Le moteur OCR local doit retourner du texte.")
        return text


class TesseractOCRAdapter:
    """Run a fixed, administrator-configured Tesseract executable safely."""

    def __init__(self, executable: str, timeout_seconds: int = 30):
        if not executable or not os.path.isabs(executable):
            raise ValueError("Le chemin Tesseract doit être absolu.")
        self.executable = executable
        self.timeout_seconds = timeout_seconds

    def extract_text(self, content: bytes, filename: str) -> str:
        pages = [content]
        if filename.lower().endswith(".pdf"):
            try:
                import pypdfium2 as pdfium
                document = pdfium.PdfDocument(content)
                pages = []
                for index in range(len(document)):
                    bitmap = document[index].render(scale=2)
                    image = bitmap.to_pil()
                    buffer = BytesIO()
                    image.save(buffer, format="PNG")
                    pages.append(buffer.getvalue())
            except Exception as error:
                raise OCRAdapterError("Le PDF ne peut pas être rasterisé pour Tesseract.") from error
        texts: list[str] = []
        for page in pages:
            texts.append(self._extract_image(page))
        return "\n".join(texts)

    def _extract_image(self, content: bytes) -> str:
        try:
            result = subprocess.run(
                [self.executable, "stdin", "stdout", "--dpi", "300"],
                input=content,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=self.timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise OCRAdapterError("Le moteur Tesseract local est indisponible ou a expiré.") from error
        if result.returncode != 0:
            raise OCRAdapterError("Tesseract n'a pas pu traiter le document.")
        return result.stdout.decode("utf-8", errors="replace")


_local_adapter: OCRAdapter | None = None


def configure_local_ocr_adapter(adapter: OCRAdapter | None) -> None:
    """Register the trusted in-process adapter selected by ``OCR_ADAPTER=local``."""

    global _local_adapter
    _local_adapter = adapter


def get_ocr_adapter(adapter_name: str, executable: str = "", timeout_seconds: int = 30) -> OCRAdapter | None:
    """Return only an explicitly registered adapter; never execute a command."""

    if adapter_name.strip().lower() != "local":
        if adapter_name.strip().lower() == "tesseract" and executable:
            return TesseractOCRAdapter(executable, timeout_seconds)
        return None
    return _local_adapter
