"""Bounded, untrusted-data-safe document extraction for TXT, MD, CSV, PDF, and DOCX."""

import csv
import io
import zipfile
from typing import Literal
from xml.etree import ElementTree as ET

from pypdf import PdfReader

SupportedFormat = Literal["txt", "md", "csv", "pdf", "docx"]
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_EXTRACTED_CHARS = 80_000
MAX_PDF_PAGES = 25
MAX_DOCX_XML_BYTES = 4 * 1024 * 1024


def detect_format(
    filename: str, content_type: str | None = None
) -> SupportedFormat | None:
    lower = filename.strip().lower()
    if lower.endswith(".pdf") or content_type == "application/pdf":
        return "pdf"
    if lower.endswith(".docx") or (
        content_type
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ):
        return "docx"
    if lower.endswith(".csv") or content_type == "text/csv":
        return "csv"
    if lower.endswith((".md", ".markdown")) or content_type == "text/markdown":
        return "md"
    if lower.endswith(".txt") or (
        content_type and content_type.startswith("text/plain")
    ):
        return "txt"
    return None


def extract_document_text(
    raw: bytes, fmt: SupportedFormat
) -> tuple[str, dict[str, object]]:
    if not raw:
        raise ValueError("empty_document")
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise ValueError("document_too_large")

    if fmt in {"txt", "md"}:
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValueError("empty_document")
        truncated = len(text) > MAX_EXTRACTED_CHARS
        return text[:MAX_EXTRACTED_CHARS], {"format": fmt, "truncated": truncated}

    if fmt == "csv":
        decoded = raw.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        lines: list[str] = []
        row_count = 0
        for row in reader:
            row_count += 1
            if row_count <= 200:
                lines.append(", ".join(cell.strip()[:120] for cell in row[:24]))
            if row_count >= 5000:
                break
        text = "\n".join(lines).strip()
        if not text:
            raise ValueError("empty_document")
        return text[:MAX_EXTRACTED_CHARS], {
            "format": "csv",
            "rows": row_count,
            "truncated": len(text) > MAX_EXTRACTED_CHARS or row_count > 200,
        }

    if fmt == "pdf":
        reader = PdfReader(io.BytesIO(raw))
        pages = reader.pages[:MAX_PDF_PAGES]
        extracted: list[str] = []
        for idx, page in enumerate(pages, 1):
            page_text = (page.extract_text() or "").strip()
            if page_text:
                extracted.append(f"[Page {idx}]\n{page_text}")
            if sum(len(chunk) for chunk in extracted) >= MAX_EXTRACTED_CHARS:
                break
        text = "\n\n".join(extracted).strip()
        if not text:
            raise ValueError("pdf_no_extractable_text")
        return text[:MAX_EXTRACTED_CHARS], {
            "format": "pdf",
            "total_pages": len(reader.pages),
            "extracted_pages": len(pages),
            "truncated": len(reader.pages) > MAX_PDF_PAGES
            or len(text) > MAX_EXTRACTED_CHARS,
        }

    if fmt == "docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise ValueError("invalid_docx")
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_DOCX_XML_BYTES:
                raise ValueError("document_too_large")
            xml_bytes = archive.read("word/document.xml")
        if b"<!DOCTYPE" in xml_bytes[:1024] or b"<!ENTITY" in xml_bytes[:1024]:
            raise ValueError("unsafe_xml_entity")
        root = ET.fromstring(xml_bytes)
        paragraphs: list[str] = []
        for para in root.iter():
            if para.tag.endswith("}p"):
                runs = [
                    node.text
                    for node in para.iter()
                    if node.tag.endswith("}t") and node.text
                ]
                line = "".join(runs).strip()
                if line:
                    paragraphs.append(line)
        text = "\n".join(paragraphs).strip()
        if not text:
            raise ValueError("empty_document")
        return text[:MAX_EXTRACTED_CHARS], {
            "format": "docx",
            "paragraphs": len(paragraphs),
            "truncated": len(text) > MAX_EXTRACTED_CHARS,
        }

    raise ValueError("unsupported_document_format")


def chunk_text(text: str, *, chunk_size: int = 480, overlap: int = 64) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    step = max(64, chunk_size - overlap)
    while start < len(clean) and len(chunks) < 64:
        piece = clean[start : start + chunk_size].strip()
        if piece:
            chunks.append(piece)
        start += step
    return chunks
