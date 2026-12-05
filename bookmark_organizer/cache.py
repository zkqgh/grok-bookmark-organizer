"""Remember classifications so a second run does not pay for the same posts.

The key includes the post text, the model, the language, and the category list.
Change any of those and the post is sent again. The cache never stores API keys.
"""

import hashlib
import json
from pathlib import Path

from bookmark_organizer.models import Bookmark, Classification


def cache_key(post: Bookmark, *, model: str, lang: str, categories: list[str]) -> str:
    blob = json.dumps(
        {
            "id": post.id,
            "text": post.text_for_model,
            "model": model,
            "lang": lang,
            "categories": list(categories),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class FileCache:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.entries: dict[str, dict] = {}
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # A broken cache should not block a run. The next save replaces it.
            self.entries = {}
            return
        entries = raw.get("entries") if isinstance(raw, dict) else None
        if isinstance(entries, dict):
            self.entries = entries

    def get(self, key: str) -> Classification | None:
        raw = self.entries.get(key)
        if not isinstance(raw, dict):
            return None
        tags = raw.get("tags")
        if not isinstance(tags, list) or "id" not in raw or "category" not in raw:
            return None
        summary = raw.get("summary")
        if not isinstance(summary, str):
            return None
        project = raw.get("project_url")
        return Classification(
            id=str(raw["id"]),
            category=str(raw["category"]),
            tags=[str(tag) for tag in tags],
            summary=summary,
            project_url=str(project) if project else None,
        )

    def put(self, key: str, item: Classification) -> None:
        self.entries[key] = {
            "id": item.id,
            "category": item.category,
            "tags": list(item.tags),
            "summary": item.summary,
            "project_url": item.project_url,
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "entries": self.entries}
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(self.path)
