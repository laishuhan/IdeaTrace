"""技术社区大类：Hacker News 搜索工具。

调用 HN Algolia 免费 API 检索帖子/讨论，返回标题/链接/热度/评论数/作者/时间。
适合判断某个想法「是否已有人在技术社区展示(Show HN)或讨论过」、找社区先例时使用。
只依赖 requests，不 import ideatrace 包（避免循环依赖）。
"""

import requests

from ideatrace.tools.registry import tool
from ideatrace.tools.community import CATEGORY

HN_SEARCH_URL = "https://hn.algolia.com/api/v1/search"


@tool(
    category=CATEGORY,
    description=(
        "在 Hacker News 上检索帖子/讨论，返回标题、链接、热度、评论数、作者、时间。"
        "适合判断某个想法「是否已有人在技术社区展示(Show HN)或讨论过」、找社区先例时使用。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "搜索关键词（建议用英文）"},
            "tags": {
                "type": "string",
                "enum": ["story", "show_hn", "ask_hn"],
                "description": "限定类型，story=全部帖子(默认)，show_hn=Show HN 展示帖，ask_hn=Ask HN 提问帖",
            },
            "hits_per_page": {
                "type": "integer",
                "description": "返回数量，默认 10",
            },
        },
        "required": ["query"],
    },
)
def hn_search(
    query: str,
    *,
    tags: str = "story",
    hits_per_page: int = 10,
    timeout: float = 15.0,
) -> dict:
    """从 HN Algolia 搜索 query，返回 {"query", "hits":[...]} 或 error。

    任何异常都转成 error dict 返回、不抛异常，让模型能兜底回答。
    """
    try:
        resp = requests.get(
            HN_SEARCH_URL,
            params={"query": query, "tags": tags, "hitsPerPage": hits_per_page},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        hits = [
            {
                "title": (h.get("title") or "").strip(),
                "url": h.get("url"),
                "points": h.get("points"),
                "num_comments": h.get("num_comments"),
                "author": h.get("author"),
                "created_at": h.get("created_at"),
            }
            for h in data.get("hits") or []
            if (h.get("title") or "").strip()
        ]
        if not hits:
            return {"query": query, "error": "Hacker News 未返回任何匹配帖子。"}
        return {"query": query, "hits": hits}
    except requests.RequestException as e:
        return {"query": query, "error": f"Hacker News 请求失败：{e}"}
    except Exception as e:  # noqa: BLE001
        return {"query": query, "error": f"Hacker News 处理出错：{e}"}


__all__ = ["hn_search"]
