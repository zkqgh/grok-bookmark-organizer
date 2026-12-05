from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_covers_the_project_in_chinese_then_english():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.startswith("# X 书签 AI 整理器\n")
    assert text.index("# English") > text.index("获取 xAI API Key")
    for snippet in (
        "XAI_API_KEY",
        "grok-4.7",
        "https://api.x.ai/v1",
        "chat/completions",
        "--dry-run",
        "sample_bookmarks.json",
        "虚构",
        "bookmark.read",
        "examples/sample_output.md",
        "MIT",
    ):
        assert snippet in text
    english = text.split("# English", 1)[1]
    assert "made-up" in english
    assert "fictional_" in english
    assert "XAI_API_KEY" in english
