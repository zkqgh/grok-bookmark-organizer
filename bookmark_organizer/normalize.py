"""Turn messy model fields into the short values we render."""

import re
from urllib.parse import urlparse

from bookmark_organizer.models import Bookmark

_URL_RE = re.compile(r"https?://[^\s<>()\]]+")
_POST_HOSTS = {"x.com", "twitter.com", "mobile.twitter.com", "t.co"}
_TAG_RE = re.compile(r"[^a-z0-9\-\u4e00-\u9fff]+")


def clean_summary(value: object, lang: str) -> str:
    if not isinstance(value, str):
        value = ""
    text = " ".join(value.split())
    if not text:
        if lang == "zh":
            return "（模型没有返回摘要）"
        return "No summary was returned."
    if len(text) > 400:
        return text[:399].rstrip() + "…"
    return text


def clean_tags(value: object, limit: int = 4) -> list[str]:
    if isinstance(value, str):
        parts = re.split(r"[,，]", value)
    elif isinstance(value, list):
        parts = value
    else:
        parts = []
    tags: list[str] = []
    for part in parts:
        if not isinstance(part, str):
            continue
        tag = part.strip().lstrip("#").lower()
        tag = _TAG_RE.sub("-", tag).strip("-")
        if not tag or tag in tags:
            continue
        tags.append(tag[:32])
        if len(tags) >= limit:
            break
    return tags


def _is_post_url(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host in _POST_HOSTS


def clean_project_url(url: object, bookmark: Bookmark) -> str | None:
    """Keep a project link only when the post actually contains that URL.

    This stops a model from inventing a repository that was not in the bookmark.
    """
    if not isinstance(url, str):
        return None
    cleaned = url.strip().rstrip(".,);]>}。，、；：")
    if not cleaned.startswith(("http://", "https://")):
        return None
    if len(cleaned) > 500 or _is_post_url(cleaned):
        return None
    if cleaned not in bookmark.text_for_model:
        return None
    return cleaned


def find_project_url(bookmark: Bookmark) -> str | None:
    """Pick a repo or docs link out of the post. GitHub and GitLab win."""
    github: list[str] = []
    others: list[str] = []
    for match in _URL_RE.findall(bookmark.text_for_model):
        cleaned = clean_project_url(match, bookmark)
        if not cleaned:
            continue
        host = urlparse(cleaned).netloc.lower()
        if "github.com" in host or "gitlab.com" in host:
            github.append(cleaned)
        else:
            others.append(cleaned)
    if github:
        return github[0]
    if others:
        return others[0]
    return None
