这个 Python 项目统一使用 `uv` 管理 Python 环境和依赖。

请按以下规则运行和调试项目：

* 不要使用 `pip install`
* 不要使用 `python -m venv`
* 不要使用 Conda
* 不要手动修改 `.venv`
* 不要直接运行系统的 `python`、`pytest` 等命令

请先检查项目中的 `pyproject.toml`、`uv.lock`、`.python-version` 和 README，理解项目所需的 Python 版本、依赖和启动方式。

如果项目依赖尚未安装，请优先执行：

`uv sync`

如果代码运行过程中发现缺少依赖，请使用：

`uv add <package>`

如果是测试、lint、格式化、类型检查等开发依赖，请使用：

`uv add --dev <package>`

所有 Python 相关命令都通过 `uv run` 执行，例如：

`uv run python main.py`

`uv run pytest`

`uv run ruff check .`

`uv run uvicorn main:app --reload`

请根据项目实际结构判断正确的启动命令，并使用 `uv run` 在项目自己的 `.venv` 环境中运行。

如果启动失败，请读取报错，判断是依赖、Python 版本、环境变量、路径还是代码问题，并继续修复和重试，直到项目能够正常启动。

不要为了绕过问题使用 `sudo` 或全局安装 Python 包。
