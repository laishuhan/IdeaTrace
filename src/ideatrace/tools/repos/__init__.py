"""代码仓库大类：从 GitHub 等平台检索开源项目。"""

CATEGORY = "代码仓库"  # 必须最先定义：github.py 在 import 时就要取它

from . import github  # noqa: E402  (CATEGORY 需先于工具模块导入)

__all__ = ["CATEGORY", "github"]
