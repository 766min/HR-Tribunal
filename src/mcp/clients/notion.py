from urllib.parse import urlparse

import httpx

from src.backend.application.ports import NotDelivered


def notion_url(value):
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname not in {"www.notion.so", "notion.so"}:
        raise ValueError("Unexpected Notion URL")
    return value


class NotionMCP:
    def __init__(self, client, parent):
        self.client = client
        self.parent = parent

    async def create(self, key, dossier):
        compensation = dossier.get("compensation")
        salary = [] if not compensation else [
            f"Salary band (reference only): {compensation['minimum']:,}–{compensation['maximum']:,} KRW"
            + (", above band" if compensation.get("above_band") else ""),
        ]
        opinions = [
            line
            for field, label in (("technical", "Technical review"), ("people", "HR review"))
            for line in (f"## {label}", *(
                f"- {row['criterion']}: {row['score']}/3" for row in dossier.get(field, [])
            ))
        ]
        request = {
            "parent": {"page_id": self.parent},
            "allow_async": False,
            "pages": [{
                "properties": {"title": f"Review {key}"},
                "content": "\n".join([
                    f"Role: {dossier['role']}",
                    f"Recommendation: {dossier['recommendation']}",
                    *salary,
                    *opinions,
                    "## Interview questions",
                    *(f"- {question}" for question in dossier["questions"]),
                ]),
            }],
        }
        try:
            result = await self.client.call("notion-create-pages", request)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            # 연결이 열리지 않았으므로 Notion에 페이지가 만들어졌을 리 없어요.
            raise NotDelivered("Notion connection failed") from exc
        # 도구 오류를 포함한 다른 실패는 페이지가 이미 만들어진 뒤에도 일어날 수 있어요. 호출한 쪽에서 먼저 조회해요.
        return notion_url(result["pages"][0]["url"])

    async def find(self, key):
        result = await self.client.call("notion-search", {"query": f"Review {key}"})
        matches = [row for row in result["results"] if row.get("title") == f"Review {key}"]
        return notion_url(matches[0]["url"]) if len(matches) == 1 else None
