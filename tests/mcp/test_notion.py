import httpx
import pytest

from src.backend.application.ports import NotDelivered
from src.mcp.clients.notion import NotionMCP
from src.mcp.clients.transport import ToolFailed


async def test_notion_recovery_requires_exact_unique_title():
    class Gateway:
        def __init__(self):
            self.results = []

        async def call(self, tool, args):
            if tool == "notion-create-pages":
                assert args["parent"] == {"page_id": "parent-id"}
                assert args["pages"][0]["properties"]["title"] == "Review run-1"
                assert args["allow_async"] is False
                content = args["pages"][0]["content"]
                assert "- api: 1/3" in content and "- reliability: 2/3" in content
                assert "Private sample quote" not in content
                return {"pages": [{"url": "https://www.notion.so/generated"}]}
            assert tool == "notion-search" and args["query"] == "Review run-1"
            return {"results": self.results}

    gateway = Gateway()
    adapter = NotionMCP(gateway, "parent-id")
    assert await adapter.create("run-1", {"role": "backend", "recommendation": "manual_review",
                                          "questions": ["Q1"],
                                          "technical": [{"criterion": "api", "score": 1, "evidence": "Private sample quote"}],
                                          "people": [{"criterion": "reliability", "score": 2}]}) == "https://www.notion.so/generated"
    gateway.results = [{"title": "Review run-10", "url": "https://www.notion.so/other"}]
    assert await adapter.find("run-1") is None
    gateway.results.append({"title": "Review run-1", "url": "https://www.notion.so/generated"})
    assert await adapter.find("run-1") == "https://www.notion.so/generated"
    gateway.results.append(dict(gateway.results[-1]))
    assert await adapter.find("run-1") is None

    dossier = {"role": "backend", "recommendation": "manual_review", "questions": ["Q1"],
               "compensation": {"minimum": 50_000_000, "maximum": 85_000_000, "above_band": True}}

    class Refused:
        async def call(self, tool, args):
            if tool == "notion-search":
                return {"results": []}
            assert "Salary band (reference only): 50,000,000–85,000,000 KRW, above band" in args["pages"][0]["content"]
            raise self.error

    refused = Refused()
    refused.error = httpx.ConnectError("refused")
    with pytest.raises(NotDelivered):
        await NotionMCP(refused, "parent-id").create("run-2", dossier)
    # 도구 오류는 페이지가 만들어진 뒤에도 날 수 있으므로 '보내지 않음'으로 처리하지 않아요.
    refused.error = ToolFailed("MCP tool failed: notion-create-pages")
    with pytest.raises(ToolFailed):
        await NotionMCP(refused, "parent-id").create("run-2", dossier)
