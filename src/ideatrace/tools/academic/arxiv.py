"""学术论文大类：arXiv 论文搜索工具。

调用 arXiv 官方 API（返回 Atom XML）检索论文，返回标题/作者/摘要/链接/日期。
只用标准库 xml.etree 解析，不 import ideatrace 包（避免循环依赖），零新依赖。
"""

import xml.etree.ElementTree as ET

import requests

from ideatrace.tools.registry import tool
from ideatrace.tools.academic import CATEGORY

ARXIV_API_URL = "http://export.arxiv.org/api/query"

_NS = {"atom": "http://www.w3.org/2005/Atom"}


def _text(entry: ET.Element, tag: str) -> str:
    """取 entry 下某个 Atom 子元素的文本，并折叠多余空白。"""
    node = entry.find(f"atom:{tag}", _NS)
    if node is None or node.text is None:
        return ""
    return " ".join(node.text.split())


@tool(
    category=CATEGORY,
    description=(
        "在 arXiv 上检索学术论文，返回标题、作者、摘要、链接、发表日期。"
        "适合判断某个想法「学术上是否已有先例」、查找相关工作/论文时使用。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "搜索关键词（建议用英文）"},
            "max_results": {
                "type": "integer",
                "description": "返回数量，默认 10，最大 50",
            },
        },
        "required": ["query"],
    },
)
def arxiv_search(query: str, *, max_results: int = 10, timeout: float = 15.0) -> dict:
    """从 arXiv 搜索 query，返回 {"query", "papers":[...]} 或 error。

    任何异常都转成 error dict 返回、不抛异常，让模型能兜底回答。
    """
    try:
        resp = requests.get(
            ARXIV_API_URL,
            params={
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": max_results,
                "sortBy": "relevance",
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.text)

        papers = []
        for entry in root.findall("atom:entry", _NS):
            title = _text(entry, "title")
            if not title:
                continue
            authors = [
                (name.text or "").strip()
                for author in entry.findall("atom:author", _NS)
                if (name := author.find("atom:name", _NS)) is not None
            ]
            papers.append(
                {
                    "title": title,
                    "authors": authors,
                    "summary": _text(entry, "summary"),
                    "url": _text(entry, "id"),
                    "published": _text(entry, "published"),
                }
            )
        if not papers:
            return {"query": query, "error": "arXiv 未返回任何匹配论文。"}
        return {"query": query, "papers": papers}
    except requests.RequestException as e:
        return {"query": query, "error": f"arXiv 请求失败：{e}"}
    except Exception as e:  # noqa: BLE001
        return {"query": query, "error": f"arXiv 处理出错：{e}"}


__all__ = ["arxiv_search"]
