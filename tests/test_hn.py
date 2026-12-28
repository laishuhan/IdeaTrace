"""hn_search 工具的解析与降级测试。"""

from ideatrace.tools.community import hn
from ideatrace.tools.community.hn import hn_search


class FakeResp:
    def __init__(self, json_data):
        self._json = json_data

    def raise_for_status(self):
        pass

    def json(self):
        return self._json


def test_hn_search_success(monkeypatch):
    payload = {
        "hits": [
            {
                "title": "Show HN: Todo to GitHub issues",
                "url": "https://example.com",
                "points": 42,
                "num_comments": 10,
                "author": "alice",
                "created_at": "2024-01-01T00:00:00Z",
            }
        ]
    }
    monkeypatch.setattr(hn.requests, "get", lambda *a, **k: FakeResp(payload))
    result = hn_search("todo issue", tags="show_hn")
    assert result["query"] == "todo issue"
    assert len(result["hits"]) == 1
    h = result["hits"][0]
    assert h["title"] == "Show HN: Todo to GitHub issues"
    assert h["points"] == 42


def test_hn_search_filters_empty_titles(monkeypatch):
    payload = {"hits": [{"title": "", "url": None}, {"title": "real", "url": "https://x"}]}
    monkeypatch.setattr(hn.requests, "get", lambda *a, **k: FakeResp(payload))
    result = hn_search("x")
    assert len(result["hits"]) == 1
    assert result["hits"][0]["title"] == "real"


def test_hn_search_empty(monkeypatch):
    monkeypatch.setattr(hn.requests, "get", lambda *a, **k: FakeResp({"hits": []}))
    result = hn_search("nothing")
    assert "error" in result


def test_hn_search_network_error(monkeypatch):
    def boom(*a, **k):
        raise hn.requests.ConnectionError("down")

    monkeypatch.setattr(hn.requests, "get", boom)
    result = hn_search("x")
    assert "error" in result
    assert "请求失败" in result["error"]
