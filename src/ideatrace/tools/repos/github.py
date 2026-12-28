"""代码仓库大类：GitHub 仓库搜索工具。

调用 GitHub REST Search API 检索开源仓库，返回项目名/描述/star/语言/链接等。
只依赖标准库 + requests，不 import ideatrace 包（避免循环依赖）。

无 token 时走匿名（搜索限流 10 次/分钟）；设置 GITHUB_TOKEN 环境变量可提升到
30 次/分钟，作为可选增强，不强制。
"""

import os

import requests

from ideatrace.tools.registry import tool
from ideatrace.tools.repos import CATEGORY

GITHUB_SEARCH_URL = "https://api.github.com/search/repositories"

_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "IdeaTrace",
}


@tool(
    category=CATEGORY,
    description=(
        "在 GitHub 上搜索开源仓库，返回项目名、描述、star 数、语言、链接、更新时间、"
        "主题标签等。适合判断「是否已有人做过类似的开源项目」、寻找参考实现或竞品时使用。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "搜索关键词（建议用英文，可含 GitHub 搜索语法，如 topic:xxx）",
            },
            "sort": {
                "type": "string",
                "enum": ["stars", "updated", "forks"],
                "description": "排序字段，默认按 star 数排序",
            },
            "order": {
                "type": "string",
                "enum": ["asc", "desc"],
                "description": "升序/降序，默认 desc",
            },
            "per_page": {
                "type": "integer",
                "description": "返回数量，默认 10，最大 100",
            },
        },
        "required": ["query"],
    },
)
def github_search(
    query: str,
    *,
    sort: str = "stars",
    order: str = "desc",
    per_page: int = 10,
    timeout: float = 15.0,
) -> dict:
    """从 GitHub 搜索 query，返回 {"query", "total_count", "repositories":[...]} 或 error。

    任何异常都转成 error dict 返回、不抛异常，让模型能兜底回答。
    """
    headers = dict(_HEADERS)
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        resp = requests.get(
            GITHUB_SEARCH_URL,
            params={"q": query, "sort": sort, "order": order, "per_page": per_page},
            headers=headers,
            timeout=timeout,
        )
        if resp.status_code != 200:
            return {
                "query": query,
                "error": f"GitHub 搜索失败（HTTP {resp.status_code}）：{resp.text[:200]}",
            }
        data = resp.json()
        repositories = [
            {
                "name": item.get("name"),
                "full_name": item.get("full_name"),
                "description": item.get("description"),
                "html_url": item.get("html_url"),
                "stars": item.get("stargazers_count"),
                "language": item.get("language"),
                "pushed_at": item.get("pushed_at"),
                "topics": item.get("topics") or [],
            }
            for item in data.get("items") or []
        ]
        return {
            "query": query,
            "total_count": data.get("total_count", 0),
            "repositories": repositories,
        }
    except requests.RequestException as e:
        return {"query": query, "error": f"GitHub 请求失败：{e}"}
    except Exception as e:  # noqa: BLE001
        return {"query": query, "error": f"GitHub 处理出错：{e}"}


__all__ = ["github_search"]
