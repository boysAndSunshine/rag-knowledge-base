"""文档解析与清洗服务（B-F01）：支持 PDF / Word(docx) / TXT / MD。

职责：
- 校验扩展名白名单、空文件、文件大小
- 按类型抽取纯文本（PDF 用 pypdf，Word 用 python-docx，TXT/MD 编码探测）
- 清洗噪音文本：统一换行、去控制字符/零宽字符、压缩空白与多余空行
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings

SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".txt", ".md")

_PDF_CID_RE = re.compile(r"\(cid:\d+\)")
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INLINE_SPACE_RE = re.compile(r"[ \t\u3000]+")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")


class DocumentError(ValueError):
    """文档处理业务异常基类。"""


class UnsupportedFileTypeError(DocumentError):
    """扩展名不在白名单内。"""


class FileEmptyError(DocumentError):
    """文件内容为空。"""


class FileTooLargeError(DocumentError):
    """文件超过大小限制。"""


class FileExtractionError(DocumentError):
    """文本抽取失败或结果为空（如扫描版 PDF 无文字层）。"""


@dataclass
class ParsedDocument:
    """一次解析的结果：清洗后的正文 + 统计信息。"""

    filename: str
    file_type: str  # pdf / docx / txt / md
    text: str
    raw_length: int
    clean_length: int
    page_count: int | None = None


def detect_extension(filename: str) -> str:
    """取小写扩展名并校验白名单；不支持则抛 UnsupportedFileTypeError。"""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            "仅支持 " + " / ".join(SUPPORTED_EXTENSIONS) + " 文件"
        )
    return suffix


def clean_text(text: str) -> str:
    """清洗抽取文本：确定性、幂等（clean(clean(x)) == clean(x)）。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _ZERO_WIDTH_RE.sub("", text)
    text = _CONTROL_RE.sub("", text)
    text = _PDF_CID_RE.sub("", text)
    lines = [_INLINE_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = _MULTI_BLANK_RE.sub("\n\n", text)
    return text.strip()


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="ignore")


def _extract_pdf(content: bytes) -> tuple[str, int]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # noqa: BLE001 - 第三方解析异常统一转业务错误
        raise FileExtractionError(f"PDF 解析失败：{exc}") from exc
    return "\n".join(pages).strip(), len(pages)


def _extract_docx(content: bytes) -> str:
    from docx import Document

    try:
        document = Document(io.BytesIO(content))
    except Exception as exc:  # noqa: BLE001
        raise FileExtractionError(f"Word 解析失败：{exc}") from exc
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts).strip()


def extract_raw_text(filename: str, content: bytes) -> tuple[str, int | None]:
    """按扩展名抽取未清洗文本；返回 (原文, PDF 页数或 None)。"""
    suffix = detect_extension(filename)
    if suffix in (".txt", ".md"):
        return _decode_text(content), None
    if suffix == ".pdf":
        return _extract_pdf(content)
    return _extract_docx(content), None


def parse_document(filename: str, content: bytes) -> ParsedDocument:
    """B-F01 主入口：校验 → 抽取 → 清洗 → 返回 ParsedDocument。"""
    suffix = detect_extension(filename)
    if not content:
        raise FileEmptyError("文件内容为空")
    if len(content) > settings.UPLOAD_MAX_BYTES:
        raise FileTooLargeError(
            f"文件超过 {settings.UPLOAD_MAX_BYTES // (1024 * 1024)}MB 限制"
        )

    raw, page_count = extract_raw_text(filename, content)
    cleaned = clean_text(raw)
    if not cleaned:
        raise FileExtractionError("未能从文件中提取到文本内容")

    return ParsedDocument(
        filename=filename,
        file_type=suffix.lstrip("."),
        text=cleaned,
        raw_length=len(raw),
        clean_length=len(cleaned),
        page_count=page_count,
    )
