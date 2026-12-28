"""网络搜索大类：百度搜索工具。

抓取 https://www.baidu.com/s 的搜索结果页，返回标题/链接/摘要。
只依赖标准库、requests、beautifulsoup4，不 import ideatrace 包（避免循环依赖）。
"""

from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from ideatrace.tools.registry import tool
from ideatrace.tools.search import CATEGORY

BAIDU_SEARCH_URL = "https://www.baidu.com/s"

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_HEADERS = {
    "User-Agent": _UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 结果块/标题/摘要的多级选择器。百度 HTML class 频繁变动，按序兜底。
_BLOCK_SELECTORS = [
    "div.result",
    "div.result-op",
    "div.c-container",
    "div[class*='result']",
    "div[class*='c-container']",
]
_TITLE_SELECTORS = ["h3 a", "h3"]
_SNIPPET_SELECTORS = [
    ".c-abstract",
    ".content-right_8Zs40",
    "span[class*='content-right']",
    ".c-span-last",
    ".c-line-clamp1",
]


@tool(
    category=CATEGORY,
    description=(
        "从百度搜索获取最新/实时信息，返回相关网页的标题、链接和摘要。"
        "适合用户询问新闻、资讯、实时动态、热点等需要最新信息的问题时使用。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "搜索关键词",
            },
        },
        "required": ["query"],
    },
)
def baidu_search(query: str, *, max_results: int = 6, timeout: float = 10.0) -> dict:
    """从百度搜索 query，返回 {"query", "results":[...]} 或 {"query", "error"}。

    任何异常都转成 error dict 返回、不抛异常，让模型能兜底回答。
    """
    try:
        resp = requests.get(
            BAIDU_SEARCH_URL,
            params={"wd": query, "ie": "utf-8"},
            headers=_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"

        soup = BeautifulSoup(resp.text, "html.parser")
        if _is_security_page(soup):
            return {
                "query": query,
                "error": "百度返回了安全验证页面（可能被反爬拦截），请稍后重试或换个说法。",
            }
        results = _extract_results(soup, max_results)
        if not results:
            return {
                "query": query,
                "error": "未能从搜索结果中解析出内容（百度页面结构可能已变化）。",
            }
        return {"query": query, "results": results}
    except requests.RequestException as e:
        return {"query": query, "error": f"搜索请求失败：{e}"}
    except Exception as e:  # noqa: BLE001
        return {"query": query, "error": f"搜索处理出错：{e}"}


def _is_security_page(soup) -> bool:
    title = soup.title.get_text(strip=True) if soup.title else ""
    return "百度安全验证" in title or "百度安全" in title


def _extract_results(soup, max_results: int) -> list[dict]:
    results: list[dict] = []
    seen: set[tuple] = set()
    for block in _pick_blocks(soup):
        item = _result_from_block(block)
        if not item:
            continue
        # 百度结果多为 /link?url=xxx 跳转链接，url= 参数是唯一标识，
        # 去重 key 必须含 query，否则同一站点的不同结果会全部撞 key。
        parsed = urlparse(item["url"])
        key = (parsed.netloc, parsed.path, parsed.query)
        if key in seen:
            continue
        seen.add(key)
        results.append(item)
        if len(results) >= max_results:
            break
    return results


def _pick_blocks(soup) -> list:
    for sel in _BLOCK_SELECTORS:
        blocks = soup.select(sel)
        if blocks:
            return blocks
    # 终极兜底：全文档 h3 内的 <a> 作为结果块
    return [h3 for h3 in soup.select("h3") if h3.select_one("a")]


def _result_from_block(block) -> dict | None:
    title_el = None
    for sel in _TITLE_SELECTORS:
        title_el = block.select_one(sel)
        if title_el is not None:
            break
    a = title_el
    if title_el is not None and title_el.name == "h3":
        a = title_el.select_one("a")
    if a is None or a.name != "a":
        return None

    title = a.get_text(" ", strip=True)
    if not title:
        return None

    url = a.get("mu") or a.get("href") or ""
    if url.startswith("//"):
        url = "https:" + url
    elif not url.startswith(("http://", "https://")):
        url = urljoin(BAIDU_SEARCH_URL, url)
    if not url or url.startswith("javascript:"):
        return None

    return {"title": title, "url": url, "snippet": _pick_snippet(block, a)}


def _pick_snippet(block, a) -> str:
    for sel in _SNIPPET_SELECTORS:
        node = block.select_one(sel)
        if node is not None:
            text = node.get_text(" ", strip=True)
            if text:
                return text
    # 兜底：整块文本去掉标题
    text = block.get_text(" ", strip=True)
    if a is not None:
        text = text.replace(a.get_text(" ", strip=True), "", 1)
    return text[:200]


__all__ = ["baidu_search"]
