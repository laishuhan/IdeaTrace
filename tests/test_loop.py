"""main.py 工具循环与 SSE 解析测试。

注意：ideatrace/__init__.py 中 `from ideatrace.main import ..., main` 会把 CLI 函数 main
绑定到包命名空间（console 入口 `ideatrace:main` 依赖它），导致 `from ideatrace import
main` / `import ideatrace.main as x` 拿到的都是函数而非模块。
因此这里用 importlib.import_module 从 sys.modules 取真正的子模块对象。
"""

import importlib
import json

import pytest

from ideatrace import tools

main_module = importlib.import_module("ideatrace.main")


@pytest.fixture(autouse=True)
def mock_api_key(monkeypatch):
    monkeypatch.setattr(main_module, "API_KEY", "test-key")


class FakeResp:
    def __init__(self, lines):
        self._lines = lines
        self.status_code = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_lines(self):
        return iter(self._lines)


def _frame(payload) -> bytes:
    return b"data: " + json.dumps(payload).encode("utf-8")


def test_iter_events_content_and_usage(monkeypatch):
    lines = [
        _frame({"choices": [{"delta": {"content": "你好"}}]}),
        _frame({"choices": [{"delta": {"content": "世界"}}]}),
        _frame({"usage": {"total_tokens": 10}}),  # 结尾 usage 帧无 choices
        b"data: [DONE]",
    ]
    monkeypatch.setattr(main_module.requests, "post", lambda *a, **k: FakeResp(lines))
    events = list(main_module._iter_events([], model="m"))
    contents = [e["text"] for e in events if e["type"] == "content"]
    assert contents == ["你好", "世界"]
    done = [e for e in events if e["type"] == "done"][0]
    assert done["usage"] == {"total_tokens": 10}
    assert not [e for e in events if e["type"] == "tool_calls"]


def test_iter_events_tool_calls_accumulation(monkeypatch):
    lines = [
        _frame(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "baidu_search",
                                        "arguments": '{"query": "热',
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        _frame(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [{"index": 0, "function": {"arguments": '点"}'}}]
                        }
                    }
                ]
            }
        ),
        b"data: [DONE]",
    ]
    monkeypatch.setattr(main_module.requests, "post", lambda *a, **k: FakeResp(lines))
    events = list(main_module._iter_events([], model="m", tools=tools.TOOLS))
    calls_events = [e for e in events if e["type"] == "tool_calls"]
    assert len(calls_events) == 1
    tc = calls_events[0]["tool_calls"][0]
    assert tc["id"] == "call_1"
    assert tc["function"]["name"] == "baidu_search"
    # arguments 是跨片段拼接的，最终应是合法 JSON
    assert json.loads(tc["function"]["arguments"]) == {"query": "热点"}


def test_iter_events_http_error_raises(monkeypatch):
    class BadResp:
        status_code = 400
        text = "bad request"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def iter_lines(self):
            return iter([])

    monkeypatch.setattr(main_module.requests, "post", lambda *a, **k: BadResp())
    with pytest.raises(RuntimeError) as exc:
        list(main_module._iter_events([], model="m"))
    assert "HTTP 400" in str(exc.value)


def test_chat_stream_tool_then_answer(monkeypatch):
    seen = []
    called = []

    def fake_iter(messages, model, tools):
        seen.append((list(messages), tools))
        if not called:
            called.append(True)
            yield {
                "type": "tool_calls",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "baidu_search", "arguments": '{"query": "热点"}'},
                    }
                ],
            }
        else:
            yield {"type": "content", "text": "这是答案"}
        yield {"type": "done", "usage": None}

    executed = []

    def fake_execute(name, arguments):
        executed.append((name, arguments))
        return {"query": "热点", "results": []}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    monkeypatch.setattr(main_module, "execute_tool", fake_execute)

    out = "".join(main_module.chat_stream([{"role": "user", "content": "hi"}]))
    assert out == "这是答案"
    assert executed == [("baidu_search", '{"query": "热点"}')]

    # 终答轮传入的消息已回填 assistant tool_calls + tool 结果
    msgs = seen[1][0]
    assert msgs[-2]["role"] == "assistant"
    assert msgs[-2]["content"] is None
    assert msgs[-2]["tool_calls"][0]["id"] == "call_1"
    assert msgs[-1]["role"] == "tool"
    assert msgs[-1]["tool_call_id"] == "call_1"
    assert json.loads(msgs[-1]["content"]) == {"query": "热点", "results": []}


def test_chat_stream_max_rounds_terminates(monkeypatch):
    def fake_iter(messages, model, tools):
        if tools is not None:
            yield {
                "type": "tool_calls",
                "tool_calls": [
                    {
                        "id": "call_x",
                        "type": "function",
                        "function": {"name": "baidu_search", "arguments": "{}"},
                    }
                ],
            }
        else:
            yield {"type": "content", "text": "兜底回答"}
        yield {"type": "done", "usage": None}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    out = "".join(main_module.chat_stream([], max_tool_rounds=2))
    assert out == "兜底回答"


def test_chat_stream_does_not_mutate_input(monkeypatch):
    def fake_iter(messages, model, tools):
        yield {"type": "content", "text": "ok"}
        yield {"type": "done", "usage": None}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    msgs = [{"role": "user", "content": "hi"}]
    list(main_module.chat_stream(msgs))
    assert msgs == [{"role": "user", "content": "hi"}]


def test_stream_once_4xx_downgrades(monkeypatch):
    seen = []

    def fake_iter(messages, model, tools):
        seen.append(tools)
        if len(seen) == 1:
            raise RuntimeError("HTTP 400：bad request")
        yield {"type": "content", "text": "降级答案"}
        yield {"type": "done", "usage": None}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    events = list(main_module._stream_once([], "m", tools.TOOLS))
    texts = [e["text"] for e in events if e["type"] == "content"]
    assert texts == ["降级答案"]
    assert seen == [tools.TOOLS, None]


def test_stream_once_5xx_raises(monkeypatch):
    def fake_iter(messages, model, tools):
        raise RuntimeError("HTTP 500：server error")

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    with pytest.raises(RuntimeError):
        list(main_module._stream_once([], "m", tools.TOOLS))


def test_ask_stream_no_tools(monkeypatch):
    seen = []

    def fake_iter(messages, model, tools):
        seen.append(tools)
        yield {"type": "content", "text": "hi"}
        yield {"type": "done", "usage": None}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    out = "".join(main_module.ask_stream([{"role": "user", "content": "x"}]))
    assert out == "hi"
    assert seen == [None]


def test_chat_stream_category_filter(monkeypatch):
    seen = []

    def fake_iter(messages, model, tools):
        seen.append(tools)
        yield {"type": "content", "text": "ok"}
        yield {"type": "done", "usage": None}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    out = "".join(main_module.chat_stream([], category="网络搜索"))
    assert out == "ok"
    # 只下发网络搜索大类的工具
    assert [t["function"]["name"] for t in seen[0]] == ["baidu_search", "web_search"]


def test_chat_stream_explicit_tools_ignores_category(monkeypatch):
    seen = []

    def fake_iter(messages, model, tools):
        seen.append(tools)
        yield {"type": "content", "text": "ok"}
        yield {"type": "done", "usage": None}

    monkeypatch.setattr(main_module, "_iter_events", fake_iter)
    out = "".join(
        main_module.chat_stream([], tools=[{"x": 1}], category="网络搜索")
    )
    assert out == "ok"
    # 显式传 tools 时 category 被忽略
    assert seen == [[{"x": 1}]]


def test_idea_search_injects_system_prompt(monkeypatch):
    seen = []

    def fake_chat(messages, model, **kwargs):
        seen.append((list(messages), kwargs))
        yield "ok"

    monkeypatch.setattr(main_module, "chat_stream", fake_chat)
    out = "".join(main_module.idea_search("做个待办转issue的工具"))
    assert out == "ok"
    msgs, kwargs = seen[0]
    assert msgs[0]["role"] == "system"
    assert "先例" in msgs[0]["content"]
    assert msgs[1] == {"role": "user", "content": "做个待办转issue的工具"}
    assert kwargs["max_tool_rounds"] == 5
