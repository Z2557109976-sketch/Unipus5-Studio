from __future__ import annotations

import io
import re
import struct
import tempfile
import time
import wave
import zipfile
import zlib
from pathlib import Path
from typing import List, Tuple
from xml.sax.saxutils import escape as xml_escape


def _wrap(text: str, width: int = 80) -> List[str]:
    out: List[str] = []
    for para in (text or "").splitlines():
        words = re.sub(r"\s+", " ", para).strip().split(" ")
        line = ""
        for w in words:
            if not w:
                continue
            if not line:
                line = w
            elif len(line) + 1 + len(w) <= width:
                line += " " + w
            else:
                out.append(line)
                line = w
        if line:
            out.append(line)
    return out or ["Assignment submission"]


def build_pdf(text: str, title: str = "Response") -> bytes:
    lines = ([title, ""] if title else []) + _wrap(text, 80)
    pages = [lines[i : i + 40] for i in range(0, len(lines), 40)] or [["Response"]]
    page_ids = [4 + 2 * i for i in range(len(pages))]
    objs: List[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(page_ids)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, plines in enumerate(pages):
        ops = ["BT", "/F1 11 Tf", "64 756 Td", "16 TL"]
        for ln in plines:
            s = ln.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.extend([f"({s}) Tj", "T*"])
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1", "replace")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>".encode())
        objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    buf, offsets = bytearray(b"%PDF-1.4\n"), [0]
    for n, o in enumerate(objs, 1):
        offsets.append(len(buf))
        buf.extend(f"{n} 0 obj\n".encode() + o + b"\nendobj\n")
    xref = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode())
    buf.extend(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(buf)


def build_docx(text: str, title: str = "Response") -> bytes:
    paras = [f'<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>{xml_escape(title)}</w:t></w:r></w:p>'] if title else []
    paras += [f'<w:p><w:r><w:t xml:space="preserve">{xml_escape(ln)}</w:t></w:r></w:p>' for ln in (text or "Response").splitlines()]
    doc = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(paras) + "<w:sectPr/></w:body></w:document>"
    )
    ct = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc)
    return out.getvalue()


def build_png(width: int = 400, height: int = 300) -> bytes:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    rows = bytearray()
    bg, border = bytes((248, 249, 251)), bytes((26, 115, 232))
    for y in range(height):
        rows.append(0)
        rows.extend(border * width if y < 4 or y >= height - 4 else border * 4 + bg * (width - 8) + border * 4)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + _chunk(b"IDAT", zlib.compress(bytes(rows))) + _chunk(b"IEND", b"")


def build_wav(seconds: float = 1.0, rate: int = 16000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * int(seconds * rate))
    return out.getvalue()


async def create_attachment_file(text: str, accept: str, tts_engine=None) -> Tuple[str, str]:
    """Create a temporary file matching `<input type=file accept=...>` constraints."""
    acc = (accept or "").lower()
    stamp = int(time.time() * 1000)
    tmp = Path(tempfile.gettempdir())
    if any(k in acc for k in ("audio", ".mp3", ".wav")):
        if tts_engine and tts_engine.enabled:
            fmt, data = await tts_engine.synthesize(text)
            if data:
                p = tmp / f"u5_audio_{stamp}.{fmt}"
                p.write_bytes(data)
                return str(p), f"TTS 音频({p.name})"
        p = tmp / f"u5_audio_{stamp}.wav"
        p.write_bytes(build_wav())
        return str(p), f"备用音频({p.name})"
    if any(k in acc for k in ("image", ".png", ".jpg")):
        p = tmp / f"u5_img_{stamp}.png"
        p.write_bytes(build_png())
        return str(p), f"图片({p.name})"
    if ".docx" in acc or "wordprocessingml" in acc:
        p = tmp / f"u5_doc_{stamp}.docx"
        p.write_bytes(build_docx(text))
        return str(p), f"Word({p.name})"
    p = tmp / f"u5_doc_{stamp}.pdf"
    p.write_bytes(build_pdf(text))
    return str(p), f"PDF({p.name})"
