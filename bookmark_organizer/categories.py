"""The default topic list, and small helpers for category strings."""

import re

from bookmark_organizer.errors import AppError

# Default topics. "Other" is the bucket for posts that fit none of the rest.
DEFAULT_CATEGORIES = [
    "AI coding tools",
    "Agents & workflows",
    "Open-source projects",
    "Free APIs/models",
    "Tutorials",
    "Other",
]


def parse_categories(value: str) -> list[str]:
    """Split a comma-separated category list. Chinese commas work too."""
    parts = re.split(r"[,，]", value)
    categories = [part.strip() for part in parts if part.strip()]
    if not categories:
        raise AppError("Provide at least one category.")
    return categories


def other_category(categories: list[str]) -> str:
    for category in categories:
        if category.casefold() == "other":
            return category
    return categories[-1]


def coerce_category(value: str, categories: list[str]) -> str:
    """Map a model answer onto the configured list. Unknown values become Other."""
    if not categories:
        raise AppError("Provide at least one category.")
    folded = {category.casefold(): category for category in categories}
    match = folded.get(value.strip().casefold())
    if match:
        return match
    return other_category(categories)
