"""Plain data the rest of the package passes around."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Bookmark:
    """One saved post, after we have normalized either input shape."""

    id: str
    author: str
    text: str
    url: str
    created_at: str
    extra_urls: list[str] = field(default_factory=list)

    @property
    def text_for_model(self) -> str:
        """Post text plus expanded URLs that the short t.co link hid."""
        extras = [url for url in self.extra_urls if url and url not in self.text]
        if not extras:
            return self.text
        return self.text + "\n" + "\n".join(extras)


@dataclass
class Classification:
    """What Grok (or the mock) decided about one post."""

    id: str
    category: str
    tags: list[str]
    summary: str
    project_url: str | None


@dataclass
class OrganizedItem:
    bookmark: Bookmark
    classification: Classification
    from_cache: bool = False


@dataclass
class OrganizeResult:
    items: list[OrganizedItem]
    categories: list[str]
    model: str
    lang: str
    dry_run: bool
    cache_hits: int
    generated_at: datetime
