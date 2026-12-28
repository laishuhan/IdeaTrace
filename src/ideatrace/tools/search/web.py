"""通用英文网页搜索工具：DuckDuckGo HTML 抓取，Bing 兜底。

无需 API key：抓取 https://html.duckduckgo.com/html 的结果页，解析标题/链接/摘要；
DDG 无结果或被拦截时降级到 Bing（https://www.bing.com/search）。
只依赖 requests + beautifulsoup4，不 import ideatrace 包（避免循环依赖）。
"""

from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

from ideatrace.tools.registry import tool
from ideatrace.tools.search import CATEGORY

DDG_URL = "https://html.duckduckgo.com/html/"
BING_URL = "https://www.bing.com/search"

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_HEADERS = {
    "User-Agent": _UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_DDG_BLOCK_SELECTORS = ["div.result", "div[class*='result']"]
_BING_BLOCK_SELECTORS = ["li.b_algo"]


@tool(
    category=CATEGORY,
    description=(
        "用英文关键词搜索网页（DuckDuckGo/Bing），返回相关网页的标题、链接和摘要。"
        "适合查找英文世界的产品主页、博客、项目介绍等最新信息时使用。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "搜索关键词（建议用英文）"},
            "max_results": {"type": "integer", "description": "返回数量，默认 6"},
        },
        "required": ["query"],
    },
)
def web_search(query: str, *, max_results: int = 6, timeout: float = 10.0) -> dict:
    """英文网页搜索 query，返回 {"query", "results":[...]} 或 error。

    按 DDG → Bing 顺序尝试，单个引擎失败（异常或空结果）就降级到下一个，
    全部失败才返回 error。任何异常都不外抛，让模型能兜底回答。
    """
    last_error: str | None = None
    for engine in (_search_ddg, _search_bing):
        try:
            results = engine(query, max_results, timeout)
        except Exception as e:  # noqa: BLE001
            last_error = f"{type(e).__name__}: {e}"
            continue
        if results:
            return {"query": query, "results": results}

    if last_error:
        return {"query": query, "error": f"搜索失败：{last_error}"}
    return {
        "query": query,
        "error": "未能从搜索结果中解析出内容（页面结构可能已变化）。",
    }


def _fetch(url: str, params: dict, timeout: float) -> BeautifulSoup:
    resp = requests.get(url, params=params, headers=_HEADERS, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    return BeautifulSoup(resp.text, "html.parser")


def _search_ddg(query: str, max_results: int, timeout: float) -> list[dict]:
    soup = _fetch(DDG_URL, {"q": query}, timeout)
    results: list[dict] = []
    seen: set[str] = set()
    for block in _pick_blocks(soup, _DDG_BLOCK_SELECTORS):
        a = block.select_one("a.result__a")
        if a is None:
            continue
        title = a.get_text(" ", strip=True)
        url = _resolve_ddg_url(a.get("href") or "")
        if not title or not url or url in seen:
            continue
        seen.add(url)
        snip = block.select_one(".result__snippet")
        snippet = snip.get_text(" ", strip=True) if snip is not None else ""
        results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


def _search_bing(query: str, max_results: int, timeout: float) -> list[dict]:
    soup = _fetch(BING_URL, {"q": query}, timeout)
    results: list[dict] = []
    seen: set[str] = set()
    for block in _pick_blocks(soup, _BING_BLOCK_SELECTORS):
        a = block.select_one("h2 a")
        if a is None:
            continue
        title = a.get_text(" ", strip=True)
        url = a.get("href") or ""
        if not title or not url.startswith(("http://", "https://")) or url in seen:
            continue
        seen.add(url)
        cap = block.select_one(".b_caption p")
        snippet = cap.get_text(" ", strip=True) if cap is not None else ""
        results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


def _pick_blocks(soup: BeautifulSoup, selectors: list[str]) -> list:
    for sel in selectors:
        blocks = soup.select(sel)
        if blocks:
            return blocks
    return []


def _resolve_ddg_url(href: str) -> str:
    """DDG 的链接是 /l/?uddg=<真实url>&rut=...，解码 uddg 参数得到真实地址。"""
    if not href:
        return ""
    if href.startswith("/l/"):
        target = parse_qs(urlparse(href).query).get("uddg", [""])[0]
        if target:
            return target
    if href.startswith("//"):
        return "https:" + href
    return href


__all__ = ["web_search"]
