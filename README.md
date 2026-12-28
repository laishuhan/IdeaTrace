# IdeaTrace

IdeaTrace 帮你查找与创意相似的开源项目、学术论文、技术社区讨论和网页产品，汇总差异点与参考链接。支持命令行和 Web 界面。

## 功能

- **点子先例检索**（核心）：`uv run ideatrace "你的点子"` —— 模型会提炼中英文关键词，
  并行调用多源搜索工具，汇总成「是否已有类似项目 + 差异点 + 参考链接」。
- **Web 前端**：`uv run ideatrace-web` —— 启动本地交互聊天页（SSE 流式输出），
  视觉遵循 `awesome-design-md/design-md/apple/DESIGN.md` 的设计语言：
  单一 Action Blue 强调色、白/羊皮纸交错 tile、SF 风格排版、毛玻璃悬浮输入栏。
- **多源搜索工具**：模型会自动调用下列工具获取最新/真实信息（CLI 与 Web 均可触发）：
  - `github_search` —— GitHub 开源仓库
  - `arxiv_search` —— arXiv 学术论文
  - `hn_search` —— Hacker News / Show HN 社区讨论
  - `web_search` —— 英文网页（DuckDuckGo/Bing 兜底）
  - `baidu_search` —— 中文网页

## 使用

首次运行前，请按下方配置说明设置 API 密钥。

```bash
uv sync                  # 安装依赖
uv run ideatrace "把待办事项自动转成 GitHub issue 的工具"   # 点子先例检索（命令行）
uv run ideatrace-web          # 启动 Web 前端，访问 http://127.0.0.1:8787
```

## 配置

默认使用 Agnes AI 的 `agnes-2.5-flash` 模型。将该服务的 API 密钥设为环境变量 `IDEATRACE_API_KEY`，或将密钥单独一行保存在项目根目录的 `.ideatrace-key` 文件中。环境变量优先，本地密钥文件已加入 `.gitignore`。

服务地址和模型见 `src/ideatrace/main.py` 顶部的 `BASE_URL` 和 `MODEL`。
GitHub 搜索可设 `GITHUB_TOKEN` 环境变量提升限流（不设也能用，匿名 10 次/分钟）。

## 结构

```
src/ideatrace/
  main.py          # 核心：idea_search()（系统提示）/ ask()/ask_stream()/chat_stream()（工具循环）+ CLI
  web.py           # Web 服务：静态页 + /api/chat（SSE 流式）+ /api/health
  static/index.html # 交互前端（单文件，设计 token 内嵌）
  tools/           # 工具包：按大类组织，@tool 注册表（见 tools/registry.py）
    registry.py    # @tool 装饰器 + Tool 定义 + get_tools/categories/execute_tool
    search/        # 大类：网络搜索（baidu_search / web_search）
    repos/         # 大类：代码仓库（github_search）
    academic/      # 大类：学术论文（arxiv_search）
    community/     # 大类：技术社区（hn_search）
```

## 新增工具 / 新增大类

工具按大类子包组织，注册完全显式：

* **新增大类**：在 `tools/` 下新建子包（如 `tools/code/`），在 `__init__.py`
  里先定义 `CATEGORY` 再导入工具模块，最后在 `tools/__init__.py` 加一行
  `from . import code`。
* **新增工具**：在大类子包里新建文件，用 `@tool(category=CATEGORY, ...)`
  装饰器注册（详见 `tools/search/baidu.py` 的写法），并在大类 `__init__.py`
  加一行 import。
* **按大类挂载**：`chat_stream(..., category="网络搜索")` 只把该大类的工具
  交给模型；`get_tools(category=...)` / `categories()` 可供内省。
