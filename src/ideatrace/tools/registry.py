"""工具的注册机制：@tool 装饰器 + 注册表 + 分发。

只依赖标准库，不 import ideatrace 包（避免循环依赖）。tools/ 下各
大类子包用它注册工具，main.py 用它获取 schema 列表 / 执行工具。
"""

import json
from dataclasses import dataclass
from typing import Callable

# 注册表：name -> Tool。普通 dict 保持插入序 = 注册序 = schema 顺序，确定可预期。
_REGISTRY: dict[str, "Tool"] = {}


@dataclass(frozen=True)
class Tool:
    """一个已注册的工具：元数据 + 可调用实现。"""

    name: str
    category: str
    description: str
    parameters: dict
    func: Callable[..., dict]

    def to_schema(self) -> dict:
        """转为 OpenAI function schema（发送给模型用）。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def tool(*, name: str | None = None, category: str, description: str, parameters: dict):
    """注册工具函数的装饰器工厂。

    按 name 或函数名注册进注册表，并原样返回函数（直接调用不受影响）。
    重复注册同名工具会抛 ValueError。
    """

    def deco(func):
        tool_name = name or func.__name__
        if tool_name in _REGISTRY:
            raise ValueError(f"工具重复注册：{tool_name}")
        _REGISTRY[tool_name] = Tool(
            name=tool_name,
            category=category,
            description=description,
            parameters=parameters,
            func=func,
        )
        return func

    return deco


def get_tools(category: str | None = None) -> list[dict]:
    """返回 OpenAI 风格 schema 列表；给 category 则只返回该大类的工具。

    未知大类返回空列表（不报错），便于上层按条件筛选。
    """
    return [
        t.to_schema()
        for t in _REGISTRY.values()
        if category is None or t.category == category
    ]


def categories() -> dict[str, list[Tool]]:
    """大类 -> 该大类下的工具列表（按注册顺序），供内省/展示用。"""
    result: dict[str, list[Tool]] = {}
    for t in _REGISTRY.values():
        result.setdefault(t.category, []).append(t)
    return result


def execute_tool(name: str, arguments: str) -> dict:
    """按名字执行工具，返回 JSON 可序列化的结果 dict（不抛异常）。"""
    t = _REGISTRY.get(name)
    if t is None:
        return {"error": f"未知工具：{name}"}
    try:
        kwargs = json.loads(arguments or "{}")
        if not isinstance(kwargs, dict):
            return {"error": "工具参数必须是 JSON 对象"}
    except ValueError:
        return {"error": f"工具参数不是合法 JSON：{arguments}"}
    try:
        return t.func(**kwargs)
    except TypeError as e:
        return {"error": f"工具参数不合法：{e}"}


__all__ = ["Tool", "tool", "get_tools", "categories", "execute_tool"]
