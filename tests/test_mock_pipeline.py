import json
from datetime import datetime, timezone
from pathlib import Path

from bookmark_organizer.bookmarks import load_bookmarks
from bookmark_organizer.cache import FileCache
from bookmark_organizer.categories import DEFAULT_CATEGORIES
from bookmark_organizer.cli import main
from bookmark_organizer.mock_grok import MockClassifier
from bookmark_organizer.models import Classification
from bookmark_organizer.organize import organize
from bookmark_organizer.render import render_markdown

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "sample_bookmarks.json"
SAMPLE_OUTPUT = ROOT / "examples" / "sample_output.md"
FIXED = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

EXPECTED = {
    "1001": "AI coding tools",
    "1002": "AI coding tools",
    "1003": "Agents & workflows",
    "1004": "Agents & workflows",
    "1005": "Open-source projects",
    "1006": "Free APIs/models",
    "1007": "Tutorials",
    "1008": "Other",
}


class CountingClassifier:
    def __init__(self, inner):
        self.inner = inner
        self.calls = 0
        self.sizes: list[int] = []

    def classify_batch(self, posts, categories, lang):
        self.calls += 1
        self.sizes.append(len(posts))
        return self.inner.classify_batch(posts, categories, lang)


def _run(posts, **kwargs):
    settings = {
        "classifier": MockClassifier(),
        "cache": None,
        "categories": list(DEFAULT_CATEGORIES),
        "lang": "zh",
        "model": "mock",
        "batch_size": 8,
        "dry_run": True,
        "now": FIXED,
    }
    settings.update(kwargs)
    return organize(posts, **settings)


def test_mock_assigns_every_sample_category_and_keeps_real_links():
    posts = load_bookmarks(SAMPLE)
    result = _run(posts)
    by_id = {item.bookmark.id: item for item in result.items}
    assert [item.bookmark.id for item in result.items] == [post.id for post in posts]
    for post_id, category in EXPECTED.items():
        assert by_id[post_id].classification.category == category
    lintfox = by_id["1001"]
    assert lintfox.classification.project_url == "https://github.com/example-org/lintfox"
    assert "Lintfox" in lintfox.classification.summary
    assert by_id["1008"].classification.project_url is None
    assert by_id["1006"].classification.project_url == "https://api.willow.example/v1/embeddings"
    markdown = render_markdown(result)
    assert "没有请求 Grok" in markdown
    assert all(author in markdown for author in (post.author for post in posts))


def test_batches_and_cache_skip_a_second_run(tmp_path):
    posts = load_bookmarks(SAMPLE)
    cache = FileCache(tmp_path / "cache.json")
    first = CountingClassifier(MockClassifier())
    result = _run(posts, classifier=first, cache=cache, batch_size=3)
    assert first.calls == 3
    assert first.sizes == [3, 3, 2]
    assert result.cache_hits == 0

    second = CountingClassifier(MockClassifier())
    again = _run(posts, classifier=second, cache=FileCache(tmp_path / "cache.json"), batch_size=3)
    assert second.calls == 0
    assert again.cache_hits == len(posts)
    stored = json.loads((tmp_path / "cache.json").read_text(encoding="utf-8"))
    blob = json.dumps(stored)
    assert "XAI_API_KEY" not in blob
    assert "Bearer" not in blob


def test_language_change_is_a_cache_miss(tmp_path):
    posts = load_bookmarks(SAMPLE)[:1]
    cache = FileCache(tmp_path / "cache.json")
    _run(posts, cache=cache, lang="zh")
    counter = CountingClassifier(MockClassifier())
    result = _run(posts, cache=cache, lang="en", classifier=counter)
    assert counter.calls == 1
    assert result.cache_hits == 0
    assert result.items[0].classification.summary.startswith("Describes")


def test_cli_dry_run_matches_checked_in_sample(tmp_path):
    out = tmp_path / "sample_output.md"
    code = main(
        [
            "organize",
            str(SAMPLE),
            "-o",
            str(out),
            "--dry-run",
            "--no-cache",
            "--quiet",
            "--generated-at",
            "2026-12-05T12:00:00Z",
        ]
    )
    assert code == 0
    assert out.read_text(encoding="utf-8") == SAMPLE_OUTPUT.read_text(encoding="utf-8")


def test_cli_live_mode_requires_a_key(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    sample = tmp_path / "bookmarks.json"
    sample.write_text(
        json.dumps([{"id": "1", "author": "fictional_demo", "text": "Hello."}]),
        encoding="utf-8",
    )
    code = main(["organize", str(sample), "-o", str(tmp_path / "out.md"), "--no-cache", "--quiet"])
    assert code == 2
    assert "XAI_API_KEY" in capsys.readouterr().err


def test_cli_json_format_and_english(tmp_path):
    out = tmp_path / "out.json"
    code = main(
        [
            "organize",
            str(SAMPLE),
            "-o",
            str(out),
            "--format",
            "json",
            "--lang",
            "en",
            "--dry-run",
            "--no-cache",
            "--quiet",
            "--generated-at",
            "2026-12-05T12:00:00Z",
        ]
    )
    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["lang"] == "en"
    assert payload["engine"] == "mock"
    assert payload["total"] == 8
    assert {item["category"] for item in payload["items"]} == set(EXPECTED.values())


def test_duplicate_ids_are_rejected():
    posts = load_bookmarks(SAMPLE)[:1] * 2
    try:
        _run(posts)
    except Exception as exc:
        assert "Duplicate" in str(exc)
    else:
        raise AssertionError("expected a duplicate-id error")


def test_classifier_must_cover_every_id():
    posts = load_bookmarks(SAMPLE)[:1]

    class Drop:
        def classify_batch(self, batch, categories, lang):
            return [
                Classification(
                    id="someone-else",
                    category="Other",
                    tags=["other"],
                    summary="nope",
                    project_url=None,
                )
            ]

    try:
        _run(posts, classifier=Drop())
    except Exception as exc:
        assert "omitted" in str(exc)
    else:
        raise AssertionError("expected a missing-id error")
