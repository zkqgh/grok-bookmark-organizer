import json
from pathlib import Path

import pytest

from bookmark_organizer.bookmarks import load_bookmarks, parse_bookmarks
from bookmark_organizer.errors import AppError

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "sample_bookmarks.json"
SAMPLE_X = ROOT / "examples" / "sample_bookmarks_x_api.json"


def test_simple_list_schema():
    posts = parse_bookmarks(
        [
            {
                "id": "7",
                "author_handle": "@fictional_demo",
                "text": "Hello from a made-up post.",
                "link": "https://x.com/fictional_demo/status/7",
                "created": "2026-01-02T03:04:05Z",
            }
        ]
    )
    assert len(posts) == 1
    post = posts[0]
    assert post.id == "7"
    assert post.author == "fictional_demo"
    assert post.url == "https://x.com/fictional_demo/status/7"
    assert post.created_at == "2026-01-02T03:04:05Z"
    assert "made-up" in post.text


def test_bookmarks_wrapper_and_missing_url_is_filled_in():
    posts = parse_bookmarks(
        {
            "_comment": "ignored",
            "bookmarks": [
                {"id": 42, "username": "fictional_demo", "content": "A short note."}
            ],
        }
    )
    assert posts[0].id == "42"
    assert posts[0].author == "fictional_demo"
    assert posts[0].url == "https://x.com/fictional_demo/status/42"


def test_x_api_shape_joins_includes_users():
    posts = parse_bookmarks(
        {
            "data": [
                {
                    "id": "2001",
                    "text": "Fictional raw bookmark about diffs.",
                    "author_id": "9001",
                    "created_at": "2026-03-01T00:00:00.000Z",
                    "entities": {
                        "urls": [
                            {
                                "url": "https://t.co/example",
                                "expanded_url": "https://github.com/example-org/lintfox",
                            }
                        ]
                    },
                }
            ],
            "includes": {
                "users": [{"id": "9001", "username": "fictional_lintfox", "name": "Lintfox Example"}]
            },
        }
    )
    assert posts[0].author == "fictional_lintfox"
    assert posts[0].url == "https://x.com/fictional_lintfox/status/2001"
    assert posts[0].extra_urls == ["https://github.com/example-org/lintfox"]
    assert "github.com/example-org/lintfox" in posts[0].text_for_model


def test_x_api_unknown_author_when_user_is_missing():
    posts = parse_bookmarks(
        {"data": [{"id": "5", "text": "Orphan fictional post.", "author_id": "404"}], "includes": {"users": []}}
    )
    assert posts[0].author == "unknown"
    assert posts[0].url == "https://x.com/i/web/status/5"


def test_sample_files_are_fictional():
    posts = load_bookmarks(SAMPLE)
    assert len(posts) == 8
    assert all(post.author.startswith("fictional_") for post in posts)
    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    assert "FICTIONAL" in raw["_comment"]

    api_posts = load_bookmarks(SAMPLE_X)
    assert api_posts[0].author == "fictional_lintfox"
    assert api_posts[0].id == "2001"
    assert api_posts[0].extra_urls == ["https://github.com/example-org/lintfox"]


def test_rejects_unknown_shape_missing_text_and_bad_json(tmp_path):
    with pytest.raises(AppError, match="Unrecognized"):
        parse_bookmarks({"hello": "world"})
    with pytest.raises(AppError, match="missing text"):
        parse_bookmarks([{"id": "1", "author": "fictional_demo"}])
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    with pytest.raises(AppError, match="not valid JSON"):
        load_bookmarks(broken)
    with pytest.raises(AppError, match="File not found"):
        load_bookmarks(tmp_path / "missing.json")
