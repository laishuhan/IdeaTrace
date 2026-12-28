"""IdeaTrace 创意查新智能体。

用户提一个点子，全网搜是否有前人做过类似项目（开源 / 论文 / 社区 / 网页）。
核心入口：
- idea_search()：注入系统提示，引导模型「提炼中英文关键词 → 并行调用多源
  搜索工具 → 汇总『是否已有类似项目 + 差异点 + 参考链接』」。
- ask()/ask_stream()/chat_stream()：通用流式问答与工具循环。
- 工具按大类组织在 tools/ 包，模型可一次并行调用多个搜索工具。

依赖：requests、beautifulsoup4（见 pyproject.toml）。
配置：通过 IDEATRACE_API_KEY 或项目根目录的 .ideatrace-key 提供密钥。
"""

import json
import os
import sys
from pathlib import Path

import requests

from ideatrace.tools import execute_tool, get_tools

# 模型服务配置
_KEY_FILE = Path(__file__).resolve().parents[2] / ".ideatrace-key"
API_KEY = os.getenv("IDEATRACE_API_KEY") or (
    _KEY_FILE.read_text(encoding="utf-8").strip() if _KEY_FILE.is_file() else ""
)
BASE_URL = "https://apihub.agnes-ai.cn/v1"
MODEL = "agnes-2.5-flash"

CHAT_URL = f"{BASE_URL.rstrip('/')}/chat/completions"

# 「点子先例检索」系统提示：引导模型理解点子 → 多源并行检索 → 输出结构化结论
SYSTEM_PROMPT = (
    "你是一个「点子先例检索」助手。用户会描述一个想法或点子，你的任务是判断"
    "这个点子是否已经有人做过类似的东西，并给出参考。\n\n"
    "工作流程：\n"
    "1. 理解用户的点子，提炼出 1~3 组搜索关键词（中文 + 英文）。\n"
    "2. 并行调用多个搜索工具，尽量一次并发发出：github_search 搜开源项目、"
    "arxiv_search 搜学术论文、hn_search 搜技术社区讨论、web_search 搜英文网页、"
    "baidu_search 搜中文网页。\n"
    "3. 汇总工具返回的真实结果，给出结构化结论。\n\n"
    "回答格式（纯文本分段，不要使用 Markdown 标题，即不要输出任何 # 号）：\n"
    "结论：是否已有类似项目（已有 / 部分已有 / 未找到明显先例）\n"
    "已发现的类似项目 / 论文 / 讨论：逐条列出名称 + 链接 + 一句话说明\n"
    "与用户点子的差异点（如有）\n"
    "参考链接：汇总所有有用链接\n\n"
    "注意：\n"
    "- 开源项目/论文/社区讨论用英文关键词搜 github/arxiv/hn/web，中文信息用 baidu。\n"
    "- 某个源没结果或报错时不要放弃，继续用其他源互补。\n"
    "- 严格基于工具返回的真实内容作答，不要编造链接或项目。\n"
    "- 输出中不要出现 # 号（不要用 Markdown 标题），链接可写 [文字](url) 或直接写 URL。"
)

# 哨兵：区分「未传 tools（用默认 TOOLS）」与「显式传 None（禁用工具）」
_UNSET = object()


def _iter_events(messages: list[dict], model: str = MODEL, *, tools=None, timeout: int = 120):
    """流式调用 API，逐帧产出事件 dict。

    事件类型：
      {"type": "content", "text": str}             # delta.content 增量
      {"type": "tool_calls", "tool_calls": [...]}  # 流结束时累积的完整工具调用
      {"type": "done", "usage": dict | None}       # 流结束
    """
    if not API_KEY:
        raise RuntimeError("请先设置 IDEATRACE_API_KEY 或在项目根目录创建 .ideatrace-key")

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
    }
    if tools:
        payload["tools"] = tools

    with requests.post(
        CHAT_URL, headers=headers, json=payload, stream=True, timeout=timeout
    ) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}：{resp.text}")

        # 网关未声明 charset，iter_lines(decode_unicode=True) 会按 latin-1
        # 解码导致中文乱码，因此对原始字节统一按 UTF-8 解码。
        calls: dict[int, dict] = {}
        usage = None
        for raw in resp.iter_lines():
            if not raw or not raw.startswith(b"data: "):
                continue
            data = raw[len(b"data: ") :].strip()
            if data == b"[DONE]":
                break
            try:
                chunk = json.loads(data.decode("utf-8"))
            except ValueError:
                continue
            usage = chunk.get("usage") or usage
            choices = chunk.get("choices") or []
            if not choices:
                continue  # 结尾的 usage 事件没有 choices
            delta = choices[0].get("delta") or {}

            content = delta.get("content")
            if content:
                yield {"type": "content", "text": content}

            # arguments 是跨片段的 JSON 分片，只能原样拼接，不能逐片 parse
            for tc in delta.get("tool_calls") or []:
                index = tc.get("index", 0)
                slot = calls.setdefault(index, {"id": None, "name": None, "arguments": ""})
                if tc.get("id"):
                    slot["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["name"] = fn["name"]
                if fn.get("arguments"):
                    slot["arguments"] += fn["arguments"]

        if calls:
            yield {
                "type": "tool_calls",
                "tool_calls": [
                    {
                        "id": s["id"],
                        "type": "function",
                        "function": {"name": s["name"], "arguments": s["arguments"]},
                    }
                    for _, s in sorted(calls.items())
                ],
            }
        yield {"type": "done", "usage": usage}


def _stream_once(messages, model, tools):
    """请求一次网关；网关拒绝 tools（HTTP 4xx）时降级为无 tools 重试一次。"""
    try:
        yield from _iter_events(messages, model, tools=tools)
    except RuntimeError as e:
        if not tools or not str(e).startswith("HTTP 4"):
            raise
        yield from _iter_events(messages, model, tools=None)


def chat_stream(
    messages: list[dict],
    model: str = MODEL,
    *,
    tools=_UNSET,
    max_tool_rounds: int = 3,
    category: str | None = None,
):
    """带工具调用的流式问答，逐段产出最终回答的正文增量（契约同 ask_stream）。

    模型认为需要时自动调用 tools（默认全量大类），拿回结果后继续生成，
    直到模型产出纯文本回答。tools 传 None 可完全禁用；给 category 则
    只挂载该大类下的工具（tools 显式传值时 category 被忽略）。
    """
    messages = list(messages)  # 拷贝，不改调用方列表
    if tools is _UNSET:
        tools = get_tools(category=category)

    rounds = 0
    while True:
        calls = None
        for event in _stream_once(messages, model, tools):
            if event["type"] == "content":
                yield event["text"]
            elif event["type"] == "tool_calls":
                calls = event["tool_calls"]

        if not calls:
            return  # 本轮无工具调用，回答完成

        rounds += 1
        if rounds > max_tool_rounds:
            tools = None  # 超限：卸掉工具，下一轮直接基于已有上下文回答
            continue

        # 回显 assistant 的 tool_calls（OpenAI 兼容网关要求），再逐个回填结果
        messages.append({"role": "assistant", "content": None, "tool_calls": calls})
        for i, call in enumerate(calls):
            fn = call.get("function") or {}
            name = fn.get("name") or ""
            arguments = fn.get("arguments") or ""
            result = execute_tool(name, arguments)
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id") or f"call_{i}",
                "content": json.dumps(result, ensure_ascii=False),
            })


def ask_stream(messages: list[dict], model: str = MODEL):
    """流式调用 API（无工具），逐段产出模型的回答文本。"""
    yield from chat_stream(messages, model, tools=None)


def ask(question: str, model: str = MODEL) -> str:
    """调用 API 提问，返回模型的回答文本（单轮）。"""
    return "".join(
        ask_stream([{"role": "user", "content": question}], model)
    )


def idea_search(idea: str, model: str = MODEL):
    """「点子先例检索」：搜全网是否有前人做过类似项目，流式输出结构化结论。

    与 chat_stream 的区别仅在于注入系统提示（多源检索工作流），其余
    （多源工具、并行 tool_calls、工具循环）完全复用 chat_stream。
    max_tool_rounds 放宽到 5，给「关键词提炼 → 多波次检索」留出余量。
    """
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": idea},
    ]
    yield from chat_stream(messages, model, max_tool_rounds=5)


def main() -> None:
    idea = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""
    if not idea:
        print('用法：uv run ideatrace "你的点子"', file=sys.stderr)
        sys.exit(1)
    print(f"点子：{idea}\n")
    try:
        answer = "".join(idea_search(idea))
        print(answer)
    except Exception as e:  # noqa: BLE001
        print(f"调用失败：{e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
