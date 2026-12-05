"""Optional live fetch of X API v2 bookmarks.

Bookmarks are private. The token must be a user-context OAuth 2.0 access token
(Authorization Code with PKCE) that includes bookmark.read, tweet.read, and
users.read. An app-only bearer token cannot read this endpoint.

GET https://api.x.com/2/users/:id/bookmarks
"""

import urllib.parse

from bookmark_organizer.bookmarks import parse_x_api
from bookmark_organizer.errors import AppError
from bookmark_organizer.http_client import request_json
from bookmark_organizer.models import Bookmark

X_API_BASE = "https://api.x.com"


def fetch_bookmarks(
    token: str,
    *,
    user_id: str | None = None,
    max_posts: int = 100,
    base_url: str = X_API_BASE,
    timeout: float = 60,
    max_retries: int = 2,
    sleep=None,
    send=None,
) -> list[Bookmark]:
    cleaned = (token or "").strip()
    if not cleaned:
        raise AppError(
            "Set X_USER_ACCESS_TOKEN (or X_BEARER) to a user-context OAuth 2.0 "
            "access token with bookmark.read. File input does not need this."
        )
    if any(char in cleaned for char in "\r\n"):
        raise AppError("The X access token contains a newline. Paste it on one line.")
    if max_posts < 1:
        raise AppError("--max-posts must be at least 1.")
    if user_id is not None and not str(user_id).isdigit():
        raise AppError(
            "--user-id must be the numeric X user id. "
            "Omit it to look the account up with GET /2/users/me."
        )
    root = base_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {cleaned}",
        "User-Agent": "x-bookmarks-ai-organizer/0.1",
    }
    request_kwargs = {
        "headers": headers,
        "timeout": timeout,
        "max_retries": max_retries,
        "send": send,
    }
    if sleep is not None:
        request_kwargs["sleep"] = sleep
    if not user_id:
        me = request_json("GET", f"{root}/2/users/me", **request_kwargs)
        try:
            user_id = str(me["data"]["id"])
        except (TypeError, KeyError) as exc:
            raise AppError("X API /2/users/me did not return a user id.") from exc
    posts: list[Bookmark] = []
    pagination: str | None = None
    seen_tokens: set[str] = set()
    while len(posts) < max_posts:
        page_size = min(100, max_posts - len(posts))
        params = {
            "max_results": str(page_size),
            "tweet.fields": "author_id,created_at,entities,id,text",
            "expansions": "author_id",
            "user.fields": "id,name,username",
        }
        if pagination:
            params["pagination_token"] = pagination
        query = urllib.parse.urlencode(params)
        url = f"{root}/2/users/{user_id}/bookmarks?{query}"
        payload = request_json("GET", url, **request_kwargs)
        if not isinstance(payload, dict):
            raise AppError("X API bookmarks response was not a JSON object.")
        page = parse_x_api(payload)
        posts.extend(page)
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        nxt = meta.get("next_token")
        if not page or not isinstance(nxt, str) or not nxt or nxt in seen_tokens:
            break
        seen_tokens.add(nxt)
        pagination = nxt
    return posts[:max_posts]
