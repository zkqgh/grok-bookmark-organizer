"""Batch bookmarks, skip ones we already classified, and keep input order."""

from datetime import datetime, timezone

from bookmark_organizer.cache import FileCache, cache_key
from bookmark_organizer.errors import AppError
from bookmark_organizer.models import Bookmark, OrganizeResult, OrganizedItem


def organize(
    posts: list[Bookmark],
    *,
    classifier,
    cache: FileCache | None,
    categories: list[str],
    lang: str,
    model: str,
    batch_size: int = 8,
    dry_run: bool = False,
    now: datetime | None = None,
    log=None,
) -> OrganizeResult:
    """Classify posts in batches.

    ``classifier.classify_batch(posts, categories, lang)`` must return one
    classification per post, using the same ids.
    """
    if batch_size < 1:
        raise AppError("--batch-size must be at least 1.")
    _ensure_unique(posts)
    generated_at = now or datetime.now(timezone.utc)
    ordered: list[OrganizedItem | None] = []
    pending: list[tuple[int, Bookmark, str]] = []
    cache_hits = 0
    for post in posts:
        key = cache_key(post, model=model, lang=lang, categories=categories)
        hit = cache.get(key) if cache is not None else None
        if hit is not None and hit.id == post.id:
            cache_hits += 1
            ordered.append(OrganizedItem(bookmark=post, classification=hit, from_cache=True))
        else:
            pending.append((len(ordered), post, key))
            ordered.append(None)
    finished = 0
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        classified = classifier.classify_batch(
            [post for _, post, _ in batch],
            categories,
            lang,
        )
        by_id = {}
        for item in classified:
            if item.id in by_id:
                raise AppError(f"Classifier returned duplicate id {item.id}.")
            by_id[item.id] = item
        missing = [post.id for _, post, _ in batch if post.id not in by_id]
        if missing:
            raise AppError("Classifier omitted ids: " + ", ".join(missing))
        for index, post, key in batch:
            item = by_id[post.id]
            ordered[index] = OrganizedItem(bookmark=post, classification=item, from_cache=False)
            if cache is not None:
                cache.put(key, item)
        if cache is not None:
            cache.save()
        finished += len(batch)
        if log is not None:
            log(f"Classified {finished}/{len(pending)}.")
    items: list[OrganizedItem] = []
    for item in ordered:
        if item is None:
            raise AppError("Internal error: a bookmark was not classified.")
        items.append(item)
    return OrganizeResult(
        items=items,
        categories=list(categories),
        model=model,
        lang=lang,
        dry_run=dry_run,
        cache_hits=cache_hits,
        generated_at=generated_at,
    )


def _ensure_unique(posts: list[Bookmark]) -> None:
    seen: set[str] = set()
    for post in posts:
        if post.id in seen:
            raise AppError(f"Duplicate bookmark id: {post.id}")
        seen.add(post.id)
