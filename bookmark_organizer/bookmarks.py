"""Load bookmarks from a JSON file.

Two shapes are accepted:

* The simple documented list (or an object with a ``bookmarks`` array):
  ``id``, ``author``, ``text``, ``url``, ``created_at``.
* The raw body of X API v2 ``GET /2/users/:id/bookmarks``, including
  ``includes.users`` so we can turn ``author_id`` into a handle.
"""

import json
from pathlib import Path

from bookmark_organizer.errors import AppError
from bookmark_organizer.models import Bookmark

_AUTHOR_KEYS = ("author", "author_handle", "username", "screen_name")
_TEXT_KEYS = ("text", "full_text", "content")
_URL_KEYS = ("url", "link", "tweet_url")
_DATE_KEYS = ("created_at", "created", "date")


def load_bookmarks(path: str | Path) -> list[Bookmark]:
    file_path = Path(path)
    if not file_path.is_file():
        raise AppError(f"File not found: {file_path}")
    try:
        raw_text = file_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise AppError(f"Could not read {file_path}: {exc}") from exc
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise AppError(
            f"{file_path} is not valid JSON ({exc.msg}, line {exc.lineno})."
        ) from exc
    return parse_bookmarks(payload)


def dump_bookmarks(posts: list[Bookmark], path: str | Path) -> None:
    """Write the normalized simple schema so a live fetch can be re-run offline."""
    payload = {
        "_comment": "Normalized by x-bookmarks-ai-organizer.",
        "bookmarks": [
            {
                "id": post.id,
                "author": post.author,
                "text": post.text,
                "url": post.url,
                "created_at": post.created_at,
                "extra_urls": post.extra_urls,
            }
            for post in posts
        ],
    }
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_bookmarks(payload: object) -> list[Bookmark]:
    if isinstance(payload, list):
        return _parse_indexed(payload)
    if isinstance(payload, dict):
        if _is_x_api(payload):
            return parse_x_api(payload)
        for key in ("bookmarks", "items", "data"):
            rows = payload.get(key)
            if isinstance(rows, list):
                return _parse_indexed(rows)
        if "text" in payload or "full_text" in payload:
            return [parse_simple(payload, 0)]
    raise AppError(
        "Unrecognized bookmarks JSON. Use a list of "
        "{id, author, text, url, created_at}, or the raw X API v2 bookmarks body."
    )


def parse_x_api(payload: dict) -> list[Bookmark]:
    """Parse one page of GET /2/users/:id/bookmarks."""
    if payload.get("errors") and not payload.get("data"):
        errors = payload.get("errors")
        message = errors
        if isinstance(errors, list) and errors and isinstance(errors[0], dict):
            message = errors[0].get("message") or errors[0]
        raise AppError(f"X API error: {message}")
    data = payload.get("data") or []
    if not isinstance(data, list):
        raise AppError("X API field 'data' must be a list.")
    users: dict[str, dict] = {}
    includes = payload.get("includes") or {}
    if isinstance(includes, dict):
        for user in includes.get("users") or []:
            if isinstance(user, dict) and user.get("id") is not None:
                users[str(user["id"])] = user
    posts: list[Bookmark] = []
    for index, tweet in enumerate(data):
        if not isinstance(tweet, dict):
            raise AppError(f"X API data[{index}] is not an object.")
        author = "unknown"
        author_id = tweet.get("author_id")
        if author_id is not None and str(author_id) in users:
            user = users[str(author_id)]
            username = user.get("username") or user.get("screen_name")
            if username:
                author = str(username).lstrip("@").strip() or "unknown"
        item = dict(tweet)
        item["author"] = author
        posts.append(parse_simple(item, index))
    return posts


def _is_x_api(payload: dict) -> bool:
    data = payload.get("data")
    if not isinstance(data, list):
        return False
    if "includes" in payload:
        return True
    for item in data:
        if not isinstance(item, dict):
            continue
        if "author_id" in item and not any(key in item for key in _AUTHOR_KEYS):
            return True
    return False


def _parse_indexed(rows: list) -> list[Bookmark]:
    return [parse_simple(item, index) for index, item in enumerate(rows)]


def parse_simple(item: object, index: int) -> Bookmark:
    if not isinstance(item, dict):
        raise AppError(f"Bookmark at index {index} is not a JSON object.")
    raw_id = _first(item, "id", "id_str")
    if raw_id is None or str(raw_id).strip() == "":
        raise AppError(f"Bookmark at index {index} is missing id.")
    text = _first(item, *_TEXT_KEYS)
    if text is None or str(text).strip() == "":
        raise AppError(f"Bookmark {raw_id} is missing text.")
    author_raw = _first(item, *_AUTHOR_KEYS)
    author = str(author_raw).lstrip("@").strip() if author_raw else "unknown"
    if not author:
        author = "unknown"
    url = str(_first(item, *_URL_KEYS) or "").strip()
    created = str(_first(item, *_DATE_KEYS) or "").strip()
    extra = _urls_from_entities(item.get("entities"))
    for extra_url in item.get("extra_urls") or []:
        if isinstance(extra_url, str) and extra_url not in extra:
            extra.append(extra_url)
    post_id = str(raw_id).strip()
    if not url:
        url = status_url(author, post_id)
    return Bookmark(
        id=post_id,
        author=author,
        text=str(text).strip(),
        url=url,
        created_at=created,
        extra_urls=extra,
    )


def status_url(author: str, post_id: str) -> str:
    if author and author != "unknown":
        return f"https://x.com/{author}/status/{post_id}"
    return f"https://x.com/i/web/status/{post_id}"


def _urls_from_entities(entities: object) -> list[str]:
    if not isinstance(entities, dict):
        return []
    found: list[str] = []
    for entry in entities.get("urls") or []:
        if not isinstance(entry, dict):
            continue
        expanded = entry.get("expanded_url") or entry.get("url")
        if isinstance(expanded, str) and expanded.startswith(("http://", "https://")):
            if expanded not in found:
                found.append(expanded)
    return found


def _first(item: dict, *keys: str) -> object | None:
    for key in keys:
        if key in item and item[key] is not None:
            return item[key]
    return None
