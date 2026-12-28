"""工具包：按大类组织工具，提供注册表门面。

导入本包即触发各大类子包的 @tool 注册。新增工具：在所属大类子包的
__init__.py 加一行 import；新增大类：新建子包并在下面加一行 import。
"""

from .registry import Tool, categories, execute_tool, get_tools, tool  # noqa: F401

from . import search  # noqa: E402,F401  (触发 search 下工具的注册)
from . import repos, academic, community  # noqa: E402,F401  (触发各自大类工具的注册)

# 向后兼容：全量 schema 快照（等价旧 tools.TOOLS）
TOOLS = get_tools()

# 工具函数直通，保持旧 tools.py 的调用方式（baidu_search("热点")）
from .search import baidu, web  # noqa: E402

baidu_search = baidu.baidu_search
web_search = web.web_search
github_search = repos.github.github_search
arxiv_search = academic.arxiv.arxiv_search
hn_search = community.hn.hn_search

__all__ = [
    "TOOLS",
    "baidu_search",
    "web_search",
    "github_search",
    "arxiv_search",
    "hn_search",
    "execute_tool",
    "get_tools",
    "categories",
    "Tool",
    "tool",
    "search",
    "repos",
    "academic",
    "community",
]
