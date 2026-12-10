import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def leaf_errors(group):
    return [leaf for error in group.exceptions
            for leaf in (leaf_errors(error) if isinstance(error, BaseExceptionGroup) else [error])]


class ToolFailed(RuntimeError):
    """MCP 서버가 도구 호출에 실패했다고 응답했어요."""


class MCP:
    def __init__(self, url, token=None):
        self.url = url
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def call(self, name, arguments):
        try:
            async with httpx.AsyncClient(headers=self.headers, timeout=20) as client:
                async with streamable_http_client(self.url, http_client=client) as (reader, writer, _):
                    async with ClientSession(reader, writer) as session:
                        await session.initialize()
                        result = await session.call_tool(name, arguments)
        except BaseExceptionGroup as group:
            # MCP 클라이언트는 작업 그룹에서 실행돼요. 호출한 쪽에서 오류 종류를 구분할 수 있도록 원인 하나를 드러내요.
            leaves = leaf_errors(group)
            if len(leaves) == 1:
                raise leaves[0] from group
            raise
        if result.isError:
            raise ToolFailed(f"MCP tool failed: {name}")
        if result.structuredContent is not None:
            return result.structuredContent
        text = "\n".join(item.text for item in result.content if item.type == "text")
        try:
            return json.loads(text)
        except ValueError:
            return text
