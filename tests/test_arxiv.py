"""arxiv_search 工具的解析与降级测试。"""

from ideatrace.tools.academic import arxiv
from ideatrace.tools.academic.arxiv import arxiv_search

ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.00001</id>
    <published>2024-01-01T00:00:00Z</published>
    <title>Attention Is All You Need</title>
    <summary>  A   summary   with
       extra whitespace. </summary>
    <author><name>Alice</name></author>
    <author><name>Bob</name></author>
  </entry>
</feed>"""


class FakeResp:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def test_arxiv_search_success(monkeypatch):
    monkeypatch.setattr(arxiv.requests, "get", lambda *a, **k: FakeResp(ARXIV_ATOM))
    result = arxiv_search("attention")
    assert result["query"] == "attention"
    assert len(result["papers"]) == 1
    p = result["papers"][0]
    assert p["title"] == "Attention Is All You Need"
    assert p["authors"] == ["Alice", "Bob"]
    assert p["summary"] == "A summary with extra whitespace."
    assert p["url"] == "http://arxiv.org/abs/2401.00001"
    assert p["published"] == "2024-01-01T00:00:00Z"


def test_arxiv_search_empty(monkeypatch):
    empty = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"></feed>"""
    monkeypatch.setattr(arxiv.requests, "get", lambda *a, **k: FakeResp(empty))
    result = arxiv_search("nothing")
    assert "error" in result


def test_arxiv_search_network_error(monkeypatch):
    def boom(*a, **k):
        raise arxiv.requests.ConnectionError("down")

    monkeypatch.setattr(arxiv.requests, "get", boom)
    result = arxiv_search("x")
    assert "error" in result
    assert "请求失败" in result["error"]
