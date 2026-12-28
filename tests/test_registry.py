"""工具注册表集成测试：验证新大类正确注册。"""

from ideatrace.tools import categories, get_tools


def test_all_tools_registered():
    names = {t["function"]["name"] for t in get_tools()}
    assert names == {
        "baidu_search",
        "web_search",
        "github_search",
        "arxiv_search",
        "hn_search",
    }


def test_categories_registered():
    assert set(categories()) == {"网络搜索", "代码仓库", "学术论文", "技术社区"}


def test_get_tools_by_category():
    names = [t["function"]["name"] for t in get_tools(category="代码仓库")]
    assert names == ["github_search"]

    names = [t["function"]["name"] for t in get_tools(category="网络搜索")]
    assert names == ["baidu_search", "web_search"]

    names = [t["function"]["name"] for t in get_tools(category="学术论文")]
    assert names == ["arxiv_search"]

    names = [t["function"]["name"] for t in get_tools(category="技术社区")]
    assert names == ["hn_search"]
