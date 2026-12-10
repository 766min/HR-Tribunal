import asyncio
from base64 import b64decode
from hashlib import sha256
from io import BytesIO

import httpx
from pypdf import PdfReader

from src.backend.application.ports import Submission
from src.common.errors import InvalidInput


def parse_pdf(raw):
    if not raw.startswith(b"%PDF-") or len(raw) > 5_000_000:
        raise InvalidInput("A PDF of at most 5 MB is required")
    try:
        reader = PdfReader(BytesIO(raw))
        encrypted, count = reader.is_encrypted, len(reader.pages)
    except Exception as exc:
        raise InvalidInput("Unreadable PDF") from exc
    if encrypted or not 1 <= count <= 30:
        raise InvalidInput("Use a readable PDF of 1–30 pages")
    pages = [(p.extract_text() or "")[:30_000] for p in reader.pages]
    if not any(p.strip() for p in pages):
        raise InvalidInput("PDF contains no extractable text")
    return pages


class DriveMCP:
    """심사 폴더 바로 아래의 파일만 읽어요. 요청한 쪽이 토큰으로 접근 가능한 다른 파일까지 가져가지 못하게 해요."""

    def __init__(self, client, folder):
        self.client = client
        self.folder = folder

    async def call(self, tool, arguments):
        for attempt in range(3):
            try:
                return await self.client.call(tool, arguments)
            except (httpx.TransportError, TimeoutError):
                if attempt == 2:
                    raise
                await asyncio.sleep(0.2 * (2 ** attempt))

    async def read(self, file_id, role):
        metadata = await self.call("get_file_metadata", {"fileId": file_id})
        if not isinstance(metadata, dict) or metadata.get("parentId") != self.folder:
            raise InvalidInput("The file is not in the screening folder")
        result = await self.call("download_file_content", {"fileId": file_id, "exportMimeType": "application/pdf"})
        if not isinstance(result, dict):
            raise InvalidInput("Drive MCP must return PDF content")
        encoded = result.get("content")
        if not isinstance(encoded, str) or len(encoded) > 6_666_668:
            raise InvalidInput("Missing or oversized PDF")
        if result.get("mimeType") not in (None, "application/pdf"):
            raise InvalidInput("Expected PDF content")
        try:
            raw = b64decode(encoded, validate=True)
        except ValueError as exc:
            raise InvalidInput("Drive returned invalid Base64") from exc
        return Submission(file_id, sha256(raw).hexdigest(), role, parse_pdf(raw))
