"""技术社区大类：从 Hacker News 等技术社区检索讨论先例。"""

CATEGORY = "技术社区"  # 必须最先定义：hn.py 在 import 时就要取它

from . import hn  # noqa: E402  (CATEGORY 需先于工具模块导入)

__all__ = ["CATEGORY", "hn"]
