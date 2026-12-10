from io import BytesIO

import httpx
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject
import pytest

from live_server import serve
from src.mcp.servers.salary import salary_server
from src.common.errors import InvalidInput
from src.mcp.clients.transport import MCP
from src.mcp.clients.drive import DriveMCP, parse_pdf
from src.mcp.clients.salary import SalaryMCP


def test_pdf_parsing():
    writer = PdfWriter()
    page = writer.add_blank_page(300, 300)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 40 Td (Delivered verified API work.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    target = BytesIO()
    writer.write(target)
    assert parse_pdf(target.getvalue()) == ["Delivered verified API work."]
    with pytest.raises(ValueError):
        parse_pdf(b"not a pdf")


@pytest.mark.parametrize("json_response,mime", [(True, "application/json"), (False, "text/event-stream")])
async def test_salary_http_both_modes(json_response, mime):
    server = salary_server(json_response)
    async with serve(server.streamable_http_app()) as url:
        async with httpx.AsyncClient() as client:
            response = await client.post(f"{url}/mcp", headers={"Accept": "application/json, text/event-stream"},
                                         json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                               "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                                          "clientInfo": {"name": "test", "version": "1"}}})
            assert response.status_code == 200
            assert response.headers["content-type"].startswith(mime)
        result = await SalaryMCP(MCP(f"{url}/mcp")).check(4, 90_000_000)
        assert result["above_band"] is True


async def test_drive_reads_only_the_screening_folder():
    class Gateway:
        def __init__(self):
            self.calls = []

        async def call(self, tool, args):
            self.calls.append(tool)
            if tool == "get_file_metadata":
                return {"id": args["fileId"], "parentId": "folder-a" if args["fileId"] == "inside" else "folder-b"}
            return {"content": "bm90IGEgcGRm", "mimeType": "application/pdf"}

    gateway = Gateway()
    drive = DriveMCP(gateway, "folder-a")
    with pytest.raises(InvalidInput, match="screening folder"):
        await drive.read("someone-elses-file", "backend")
    assert gateway.calls == ["get_file_metadata"]
    with pytest.raises(InvalidInput, match="PDF"):
        await drive.read("inside", "backend")
    assert gateway.calls[-1] == "download_file_content"
