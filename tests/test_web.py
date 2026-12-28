"""web_search 工具的解析与降级测试。"""

from ideatrace.tools.search import web
from ideatrace.tools.search.web import _resolve_ddg_url, web_search

DDG_HTML = """<html><body>
  <div class="result results_links">
    <a class="result__a" href="/l/?uddg=https%3A%2F%2Fexample.com%2Fa">Example Project</a>
    <a class="result__snippet">A great example project.</a>
  </div>
  <div class="result results_links">
    <a class="result__a" href="/l/?uddg=https%3A%2F%2Fexample.com%2Fb">Another</a>
    <a class="result__snippet">Second snippet.</a>
  </div>
</body></html>"""

BING_HTML = """<html><body>
  <li class="b_algo">
    <h2><a href="https://bing.example.com/x">Bing Result</a></h2>
    <div class="b_caption"><p>Bing snippet.</p></div>
  </li>
</body></html>"""


class FakeResp:
    def __init__(self, text):
        self.text = text
        self.apparent_encoding = "utf-8"

    def raise_for_status(self):
        pass


def test_web_search_ddg(monkeypatch):
    monkeypatch.setattr(web.requests, "get", lambda *a, **k: FakeResp(DDG_HTML))
    result = web_search("example", max_results=1)
    assert result["query"] == "example"
    assert len(result["results"]) == 1
    r = result["results"][0]
    assert r["title"] == "Example Project"
    assert r["url"] == "https://example.com/a"
    assert r["snippet"] == "A great example project."


def test_resolve_ddg_url():
    assert (
        _resolve_ddg_url("/l/?uddg=https%3A%2F%2Fexample.com%2Fx")
        == "https://example.com/x"
    )
    assert _resolve_ddg_url("https://direct.example.com/x") == "https://direct.example.com/x"
    assert _resolve_ddg_url("//example.com/x") == "https://example.com/x"
    assert _resolve_ddg_url("") == ""


def test_web_search_falls_back_to_bing(monkeypatch):
    def fake_get(url, **kwargs):
        if "duckduckgo" in url:
            return FakeResp("<html><body></body></html>")  # DDG 空结果
        return FakeResp(BING_HTML)

    monkeypatch.setattr(web.requests, "get", fake_get)
    result = web_search("example")
    assert len(result["results"]) == 1
    assert result["results"][0]["title"] == "Bing Result"
    assert result["results"][0]["url"] == "https://bing.example.com/x"


def test_web_search_ddg_error_falls_back_to_bing(monkeypatch):
    def fake_get(url, **kwargs):
        if "duckduckgo" in url:
            raise web.requests.ConnectionError("reset")
        return FakeResp(BING_HTML)

    monkeypatch.setattr(web.requests, "get", fake_get)
    result = web_search("example")
    assert len(result["results"]) == 1
    assert result["results"][0]["title"] == "Bing Result"


def test_web_search_no_results(monkeypatch):
    monkeypatch.setattr(
        web.requests, "get", lambda *a, **k: FakeResp("<html><body></body></html>")
    )
    result = web_search("nothing")
    assert "error" in result


def test_web_search_network_error(monkeypatch):
    def boom(*a, **k):
        raise web.requests.ConnectionError("down")

    monkeypatch.setattr(web.requests, "get", boom)
    result = web_search("x")
    assert "error" in result
    assert "down" in result["error"]
