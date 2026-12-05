from datetime import datetime, timezone

from bookmark_organizer.models import Bookmark, Classification, OrganizeResult, OrganizedItem
from bookmark_organizer.render import render_json, render_markdown


def _result() -> OrganizeResult:
    bookmark = Bookmark(
        id="1001",
        author="fictional_lintfox",
        text="Lintfox reviews Python diffs. https://github.com/example-org/lintfox",
        url="https://x.com/fictional_lintfox/status/1001",
        created_at="2026-02-02T09:00:00Z",
    )
    other = Bookmark(
        id="1008",
        author="fictional_bluemug",
        text="Tuesday coffee, nothing else.",
        url="https://x.com/fictional_bluemug/status/1008",
        created_at="2026-02-09T00:00:00Z",
    )
    items = [
        OrganizedItem(
            bookmark=bookmark,
            classification=Classification(
                id="1001",
                category="AI coding tools",
                tags=["ai-coding", "python"],
                summary="介绍了 AI 编程工具「Lintfox」。",
                project_url="https://github.com/example-org/lintfox",
            ),
        ),
        OrganizedItem(
            bookmark=other,
            classification=Classification(
                id="1008",
                category="Other",
                tags=["other"],
                summary="先归到其他。",
                project_url=None,
            ),
        ),
    ]
    return OrganizeResult(
        items=items,
        categories=["AI coding tools", "Other"],
        model="mock",
        lang="zh",
        dry_run=True,
        cache_hits=1,
        generated_at=datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc),
    )


def test_markdown_groups_items_and_shows_stats():
    text = render_markdown(_result())
    assert text.startswith("# X 书签整理\n")
    assert "| 条数 | 2 |" in text
    assert "| 缓存命中 | 1 |" in text
    assert "| AI coding tools | 1 |" in text
    assert "| Other | 1 |" in text
    assert "## AI coding tools" in text
    assert text.index("## AI coding tools") < text.index("## Other")
    assert "介绍了 AI 编程工具「Lintfox」。" in text
    assert "[@fictional_lintfox](https://x.com/fictional_lintfox)" in text
    assert "<https://x.com/fictional_lintfox/status/1001>" in text
    assert "<https://github.com/example-org/lintfox>" in text
    assert "`ai-coding` `python`" in text
    assert "2026-02-02" in text
    # The coffee post has no project link, so that line is omitted.
    coffee = text.split("## Other", 1)[1]
    assert "项目" not in coffee
    assert "先归到其他。" in text
    assert "2026-12-05 12:00 UTC" in text


def test_english_markdown_uses_english_labels():
    result = _result()
    result.lang = "en"
    result.dry_run = False
    result.model = "grok-4.7"
    text = render_markdown(result)
    assert text.startswith("# X Bookmarks, organized\n")
    assert "Organized by Grok" in text
    assert "| Bookmarks | 2 |" in text
    assert "| Model | grok-4.7 |" in text
    assert "- Author: [@fictional_lintfox](https://x.com/fictional_lintfox)" in text
    assert "- Tags: `ai-coding` `python`" in text


def test_json_format_round_trip():
    import json

    payload = json.loads(render_json(_result()))
    assert payload["engine"] == "mock"
    assert payload["dry_run"] is True
    assert payload["total"] == 2
    assert payload["stats"][0] == {"category": "AI coding tools", "count": 1}
    assert payload["items"][0]["project_url"] == "https://github.com/example-org/lintfox"
    assert payload["items"][1]["project_url"] is None
    assert payload["items"][1]["author"] == "fictional_bluemug"
