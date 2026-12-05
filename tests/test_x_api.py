import json

import pytest

from bookmark_organizer.errors import AppError
from bookmark_organizer.x_api import fetch_bookmarks


def test_missing_token_does_not_call_the_network():
    def send(*_args, **_kwargs):
        raise AssertionError("network should not be used")

    with pytest.raises(AppError, match="X_USER_ACCESS_TOKEN"):
        fetch_bookmarks("", send=send)


def test_user_id_must_be_numeric():
    with pytest.raises(AppError, match="numeric"):
        fetch_bookmarks("token", user_id="@fictional_demo", send=lambda *_args, **_kwargs: (200, {}, "{}"))


def test_fetch_looks_up_me_and_follows_pagination():
    seen = []

    def send(method, url, headers, body, timeout):
        seen.append(url)
        assert method == "GET"
        assert headers["Authorization"] == "Bearer user-token"
        assert body is None
        if url.endswith("/2/users/me"):
            return 200, {}, json.dumps({"data": {"id": "55", "username": "fictional_me"}})
        if "pagination_token" not in url:
            assert "/2/users/55/bookmarks?" in url
            return 200, {}, json.dumps(
                {
                    "data": [
                        {
                            "id": "1",
                            "text": "First fictional bookmark about Lintfox diffs.",
                            "author_id": "7",
                        }
                    ],
                    "includes": {"users": [{"id": "7", "username": "fictional_lintfox"}]},
                    "meta": {"next_token": "PAGE2"},
                }
            )
        assert "pagination_token=PAGE2" in url
        return 200, {}, json.dumps(
            {
                "data": [
                    {
                        "id": "2",
                        "text": "Second fictional bookmark about coffee.",
                        "author_id": "8",
                    }
                ],
                "includes": {"users": [{"id": "8", "username": "fictional_bluemug"}]},
                "meta": {},
            }
        )

    posts = fetch_bookmarks("user-token", max_posts=2, send=send, sleep=lambda _seconds: None)
    assert [post.id for post in posts] == ["1", "2"]
    assert posts[0].author == "fictional_lintfox"
    assert posts[1].author == "fictional_bluemug"
    assert any(url.endswith("/2/users/me") for url in seen)
    assert len(seen) == 3


def test_x_api_error_object_is_reported():
    def send(method, url, headers, body, timeout):
        return 200, {}, json.dumps({"errors": [{"message": "not allowed"}]})

    with pytest.raises(AppError, match="not allowed"):
        fetch_bookmarks("token", user_id="55", send=send, sleep=lambda _seconds: None)
