"""github_search 工具的解析与降级测试。"""

from ideatrace.tools.repos import github
from ideatrace.tools.repos.github import github_search


class FakeResp:
    def __init__(self, status_code, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data
        self.text = text

    def json(self):
        return self._json


def test_github_search_success(monkeypatch):
    payload = {
        "total_count": 2,
        "items": [
            {
                "name": "todo-issue",
                "full_name": "alice/todo-issue",
                "description": "convert todos to issues",
                "html_url": "https://github.com/alice/todo-issue",
                "stargazers_count": 120,
                "language": "Python",
                "pushed_at": "2026-01-01T00:00:00Z",
                "topics": ["todo", "github"],
            }
        ],
    }
    monkeypatch.setattr(github.requests, "get", lambda *a, **k: FakeResp(200, payload))
    result = github_search("todo to issue")
    assert result["query"] == "todo to issue"
    assert result["total_count"] == 2
    assert len(result["repositories"]) == 1
    r = result["repositories"][0]
    assert r["full_name"] == "alice/todo-issue"
    assert r["stars"] == 120
    assert r["topics"] == ["todo", "github"]


def test_github_search_http_error(monkeypatch):
    monkeypatch.setattr(
        github.requests, "get", lambda *a, **k: FakeResp(403, text="rate limited")
    )
    result = github_search("x")
    assert "error" in result
    assert "403" in result["error"]


def test_github_search_network_error(monkeypatch):
    def boom(*a, **k):
        raise github.requests.ConnectionError("down")

    monkeypatch.setattr(github.requests, "get", boom)
    result = github_search("x")
    assert "error" in result
    assert "请求失败" in result["error"]


def test_github_search_injects_token(monkeypatch):
    seen = {}

    def fake_get(url, **kwargs):
        seen["headers"] = kwargs["headers"]
        return FakeResp(200, {"total_count": 0, "items": []})

    monkeypatch.setattr(github.requests, "get", fake_get)
    monkeypatch.setenv("GITHUB_TOKEN", "tok123")
    github_search("x")
    assert seen["headers"]["Authorization"] == "Bearer tok123"


def test_github_search_no_token(monkeypatch):
    seen = {}

    def fake_get(url, **kwargs):
        seen["headers"] = kwargs["headers"]
        return FakeResp(200, {"total_count": 0, "items": []})

    monkeypatch.setattr(github.requests, "get", fake_get)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    github_search("x")
    assert "Authorization" not in seen["headers"]
