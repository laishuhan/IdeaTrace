"""baidu_search 工具的解析与降级测试。"""

from bs4 import BeautifulSoup

from ideatrace.tools import execute_tool
from ideatrace.tools.search import baidu
from ideatrace.tools.search.baidu import _extract_results, baidu_search

FIXTURE_HTML = """<html><head><title>热点_百度搜索</title></head>
<body><div id="content_left">
  <div class="result c-container" id="1">
    <h3 class="t"><a href="/link?url=abc" mu="https://news.example.com/a">今日热点新闻</a></h3>
    <div class="c-abstract">摘要：今日热点新闻内容。</div>
  </div>
  <div class="result c-container" id="2">
    <h3 class="t"><a href="/link?url=def" mu="https://tech.example.com/b">技术资讯</a></h3>
    <div class="c-abstract">技术资讯摘要。</div>
  </div>
  <div class="result c-container" id="3">
    <h3 class="t"><a href="/link?url=abc" mu="https://news.example.com/a">重复链接标题</a></h3>
    <div class="c-abstract">重复链接摘要。</div>
  </div>
</div></body></html>"""


def _results(html, max_results=6):
    return _extract_results(BeautifulSoup(html, "html.parser"), max_results)


def test_extract_title_url_snippet_dedup():
    results = _results(FIXTURE_HTML)
    assert len(results) == 2  # 重复链接被去重
    first = results[0]
    assert first["title"] == "今日热点新闻"
    assert first["url"] == "https://news.example.com/a"  # 优先取 mu 真实地址
    assert first["snippet"].startswith("摘要")


def test_extract_max_results_truncates():
    results = _results(FIXTURE_HTML, max_results=1)
    assert len(results) == 1


def test_extract_relative_href_fallback():
    html = """<div class="result"><h3><a href="/link?url=xyz">标题B</a></h3></div>"""
    results = _results(html)
    assert results[0]["title"] == "标题B"
    assert results[0]["url"] == "https://www.baidu.com/link?url=xyz"


def test_extract_bare_h3_fallback():
    html = """<div id="content_left"><h3><a href="https://x.com/1">裸标题</a></h3></div>"""
    results = _results(html)
    assert results[0]["title"] == "裸标题"
    assert results[0]["url"] == "https://x.com/1"


class FakeResp:
    status_code = 200

    def __init__(self, text):
        self.text = text
        self.apparent_encoding = "utf-8"

    def raise_for_status(self):
        pass


def test_security_page_returns_error(monkeypatch):
    html = "<html><head><title>百度安全验证</title></head><body></body></html>"
    monkeypatch.setattr(baidu.requests, "get", lambda *a, **k: FakeResp(html))
    result = baidu_search("热点")
    assert "error" in result
    assert "安全验证" in result["error"]


def test_connection_error_returns_error(monkeypatch):
    def boom(*a, **k):
        raise baidu.requests.ConnectionError("network down")

    monkeypatch.setattr(baidu.requests, "get", boom)
    result = baidu_search("热点")
    assert "error" in result
    assert "搜索请求失败" in result["error"]


def test_empty_page_returns_error(monkeypatch):
    html = (
        "<html><head><title>xxx</title></head>"
        "<body><div id='content_left'></div></body></html>"
    )
    monkeypatch.setattr(baidu.requests, "get", lambda *a, **k: FakeResp(html))
    result = baidu_search("不存在的内容")
    assert "error" in result


def test_baidu_search_success(monkeypatch):
    monkeypatch.setattr(baidu.requests, "get", lambda *a, **k: FakeResp(FIXTURE_HTML))
    result = baidu_search("热点", max_results=2)
    assert result["query"] == "热点"
    assert len(result["results"]) == 2


def test_execute_tool_unknown():
    result = execute_tool("nope", "{}")
    assert "未知工具" in result["error"]


def test_execute_tool_bad_json():
    result = execute_tool("baidu_search", "{bad")
    assert "不是合法 JSON" in result["error"]


def test_execute_tool_non_object_args():
    result = execute_tool("baidu_search", "[]")
    assert "必须是 JSON 对象" in result["error"]
