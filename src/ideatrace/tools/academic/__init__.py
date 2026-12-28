"""学术论文大类：从 arXiv 等平台检索学术先例。"""

CATEGORY = "学术论文"  # 必须最先定义：arxiv.py 在 import 时就要取它

from . import arxiv  # noqa: E402  (CATEGORY 需先于工具模块导入)

__all__ = ["CATEGORY", "arxiv"]
