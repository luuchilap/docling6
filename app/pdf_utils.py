import logging
import re
from pathlib import Path
from typing import List, Optional

from docling.document_converter import DocumentConverter
from pypdf import PdfReader


logger = logging.getLogger(__name__)


def extract_text_from_document(path: Path) -> str:
    """
    Extract text from a document using Docling.

    Supports multiple formats (PDF, DOCX, PPTX, XLSX, HTML/MD/CSV, images).
    For PDFs, falls back to `extract_text_from_pdf_fallback` on failure.
    """
    path = Path(path)
    logger.info("Extracting text with Docling from %s", path)

    try:
        converter = DocumentConverter()
        result = converter.convert(str(path))
        # Prefer markdown/text export; adjust if your version exposes a different API
        doc = result.document
        # Try common export methods in order
        text = ""
        for attr in ("export_to_markdown", "export_to_text", "export_to_plain_text"):
            if hasattr(doc, attr):
                text = getattr(doc, attr)()
                break
        if text and isinstance(text, str) and text.strip():
            return text
    except Exception as exc:  # pragma: no cover - defensive logging
        logger.warning("Docling parsing failed for %s: %s", path, exc)

    if path.suffix.lower() == ".pdf":
        logger.info("Falling back to pypdf for %s", path)
        return extract_text_from_pdf_fallback(path)

    raise RuntimeError(f"Unable to extract text from document: {path}")


def extract_text_from_pdf_fallback(path: Path) -> str:
    """
    Fallback PDF text extraction using pypdf.
    """
    path = Path(path)
    reader = PdfReader(str(path))
    pages_text: List[str] = []
    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
        except Exception:  # pragma: no cover - defensive
            page_text = ""
        pages_text.append(page_text)
    text = "\n".join(pages_text)
    return text


def _split_into_sentences(text: str) -> List[str]:
    """
    Very simple sentence splitter based on punctuation.
    Not language-perfect, but adequate for chunking.
    """
    # Normalize whitespace
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []

    # Split on . ? ! while keeping the delimiter
    parts = re.split(r"([.!?])", normalized)
    sentences: List[str] = []
    current = ""
    for part in parts:
        if not part:
            continue
        current += part
        if part in ".!?":
            sentences.append(current.strip())
            current = ""
    if current.strip():
        sentences.append(current.strip())
    return sentences


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 200,
    max_chunks: Optional[int] = None,
) -> List[str]:
    """
    Chunk text into overlapping segments of approximately `chunk_size` characters,
    with `overlap` characters of context, attempting to respect sentence boundaries.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    sentences = _split_into_sentences(text)
    if not sentences:
        return []

    chunks: List[str] = []
    current_chunk: List[str] = []
    current_len = 0

    for sentence in sentences:
        sentence_len = len(sentence) + 1  # account for space/newline
        if current_len + sentence_len <= chunk_size:
            current_chunk.append(sentence)
            current_len += sentence_len
        else:
            if current_chunk:
                chunk_text_str = " ".join(current_chunk).strip()
                chunks.append(chunk_text_str)

                if max_chunks is not None and len(chunks) >= max_chunks:
                    break

                # Build overlap window from end of previous chunk
                overlap_chars = chunk_text_str[-overlap:]
                current_chunk = [overlap_chars] if overlap_chars.strip() else []
                current_len = len(overlap_chars)

            current_chunk.append(sentence)
            current_len += sentence_len

    if current_chunk and (max_chunks is None or len(chunks) < max_chunks):
        chunk_text_str = " ".join(current_chunk).strip()
        chunks.append(chunk_text_str)

    logger.info(
        "Chunked text into %d chunks (chunk_size=%d, overlap=%d)",
        len(chunks),
        chunk_size,
        overlap,
    )
    return chunks


