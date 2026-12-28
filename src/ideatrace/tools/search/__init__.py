"""网络搜索大类：从互联网获取实时信息的工具。"""

CATEGORY = "网络搜索"  # 必须最先定义：baidu.py 在 import 时就要取它

from . import baidu  # noqa: E402  (CATEGORY 需先于工具模块导入)
from . import web  # noqa: E402

__all__ = ["CATEGORY", "baidu", "web"]
