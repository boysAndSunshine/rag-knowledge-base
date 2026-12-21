"""B-F01 文档解析与清洗测试：PDF / Word / TXT / MD + 校验与清洗。"""
import io

import pytest

from app.services import parser
from app.services.parser import (
    FileEmptyError,
    FileExtractionError,
    FileTooLargeError,
    UnsupportedFileTypeError,
    clean_text,
    parse_document,
)


def _minimal_pdf(text: str) -> bytes:
    """生成只含一行英文文本的最小合法 PDF（供 pypdf 抽取测试）。"""
    content = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % index + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += b"xref\n0 %d\n" % (len(objects) + 1)
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref_pos,
    )
    return bytes(out)


def test_parse_txt_utf8_and_gb18030() -> None:
    parsed = parse_document("note.txt", "第一行\n第二行".encode("utf-8-sig"))
    assert parsed.file_type == "txt"
    assert parsed.text == "第一行\n第二行"
    gbk = parse_document("legacy.md", "中文 GBK 文本".encode("gb18030"))
    assert gbk.text == "中文 GBK 文本"
    assert gbk.file_type == "md"


def test_parse_docx_paragraphs_and_tables() -> None:
    from docx import Document

    document = Document()
    document.add_paragraph("产品说明：支持流式输出")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "指标"
    table.cell(0, 1).text = "目标"
    buffer = io.BytesIO()
    document.save(buffer)

    parsed = parse_document("plan.docx", buffer.getvalue())
    assert parsed.file_type == "docx"
    assert "产品说明：支持流式输出" in parsed.text
    assert "指标 | 目标" in parsed.text


def test_parse_pdf_text_and_page_count() -> None:
    parsed = parse_document("hello.pdf", _minimal_pdf("Hello PDF"))
    assert parsed.file_type == "pdf"
    assert "Hello PDF" in parsed.text
    assert parsed.page_count == 1


def test_clean_text_normalizes_noise() -> None:
    raw = "  标题  \r\n\r\n\r\n\u200b正文\x00内容\t\u3000多余   空白\r结尾  "
    cleaned = clean_text(raw)
    assert cleaned == "标题\n\n正文内容 多余 空白\n结尾"
    # 幂等：重复清洗不再变化
    assert clean_text(cleaned) == cleaned


def test_parse_unsupported_extension() -> None:
    with pytest.raises(UnsupportedFileTypeError):
        parse_document("photo.png", b"x")


def test_parse_empty_file() -> None:
    with pytest.raises(FileEmptyError):
        parse_document("empty.txt", b"")


def test_parse_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parser.settings, "UPLOAD_MAX_BYTES", 8)
    with pytest.raises(FileTooLargeError):
        parse_document("big.txt", b"123456789")


def test_parse_invalid_pdf() -> None:
    with pytest.raises(FileExtractionError):
        parse_document("broken.pdf", b"not a pdf")
