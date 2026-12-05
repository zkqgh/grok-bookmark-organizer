"""Keyword classifier used by --dry-run.

It does not call Grok. It exists so someone can try the command and read a
Markdown file before they have an API key. The live path is GrokClient.
"""

import re

from bookmark_organizer.categories import other_category
from bookmark_organizer.models import Bookmark, Classification
from bookmark_organizer.normalize import find_project_url

# Checked in order. The first match wins, so "tutorial" beats a GitHub link
# in the same post, and "agent" beats a generic open-source link.
_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Tutorials", ("tutorial", "how to", "how-to", "guide", "教程", "步骤")),
    ("Free APIs/models", ("free api", "embeddings", "open weights", "endpoint", "免费")),
    ("Agents & workflows", ("agent", "workflow", "智能体", "工作流")),
    ("AI coding tools", ("coding", "linter", "lint", "ide", "diff", "编程", "代码")),
    ("Open-source projects", ("open-source", "open source", "github.com", "gitlab.com", "开源")),
]

_SLUGS = {
    "AI coding tools": "ai-coding",
    "Agents & workflows": "agents",
    "Open-source projects": "open-source",
    "Free APIs/models": "free-api",
    "Tutorials": "tutorial",
    "Other": "other",
}

_KEYWORDS = (
    ("python", "python"),
    ("agent", "agent"),
    ("workflow", "workflow"),
    ("tutorial", "tutorial"),
    ("embedding", "embeddings"),
    ("ide", "ide"),
    ("diff", "diff"),
    ("cache", "cache"),
    ("yaml", "yaml"),
    ("github", "github"),
    ("gitlab", "gitlab"),
    ("api", "api"),
)

_NAME_STOP = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "your",
    "into",
    "this",
    "that",
    "just",
    "shipped",
    "tried",
    "demo",
    "tutorial",
    "fictional",
    "repo",
    "endpoint",
    "notes",
    "bookmark",
    "named",
    "sample",
    "code",
    "free",
    "tuesday",
    "coffee",
    "only",
    "not",
    "how",
    "raw",
}
_NAME_SKIP = {"URL", "API", "YAML", "JSON", "IDE", "AI", "HTTP", "HTTPS"}
_NAME_RE = re.compile(r"\b[A-Z][A-Za-z0-9]{2,}(?:\s+[A-Z][A-Za-z0-9]{2,})?\b")

_SUMMARY_ZH = {
    "AI coding tools": "介绍了 AI 编程工具{name}，用来在终端或编辑器里辅助写代码、查看改动。",
    "Agents & workflows": "介绍了智能体工作流{name}，把多步任务串成可以自动执行的流程。",
    "Open-source projects": "分享了开源项目{name}，并给出了可以打开的仓库或主页。",
    "Free APIs/models": "介绍了可以免费试用的接口或模型{name}，适合拿来做小实验。",
    "Tutorials": "这是一份教程{name}，用较短的步骤讲清一件具体的事。",
    "Other": "这条书签对不上预设的技术分类，先归到「其他」。",
}

_SUMMARY_EN = {
    "AI coding tools": "Describes the AI coding tool{name} for writing code or reviewing changes in a terminal or editor.",
    "Agents & workflows": "Describes the agent workflow{name}, which chains steps into a process that can run on its own.",
    "Open-source projects": "Shares the open-source project{name}, with a repository or homepage to open.",
    "Free APIs/models": "Describes the free API or model{name}, handy for a small experiment.",
    "Tutorials": "A short tutorial{name} that walks through one concrete task.",
    "Other": "This bookmark does not match the configured topics, so it stays in Other.",
}


class MockClassifier:
    """Drop-in stand-in for GrokClient.classify_batch."""

    def classify_batch(
        self,
        posts: list[Bookmark],
        categories: list[str],
        lang: str,
    ) -> list[Classification]:
        return [self.classify_one(post, categories, lang) for post in posts]

    def classify_one(
        self,
        post: Bookmark,
        categories: list[str],
        lang: str,
    ) -> Classification:
        category = pick_category(post.text_for_model, categories)
        return Classification(
            id=post.id,
            category=category,
            tags=tags_for(post, category),
            summary=summarize(post, category, lang),
            project_url=find_project_url(post),
        )


def pick_category(text: str, categories: list[str]) -> str:
    lowered = text.lower()
    folded = {category.casefold(): category for category in categories}
    for canonical, words in _RULES:
        if any(word in lowered for word in words):
            match = folded.get(canonical.casefold())
            if match:
                return match
            return other_category(categories)
    return other_category(categories)


def summarize(post: Bookmark, category: str, lang: str) -> str:
    name = guess_name(post.text)
    templates = _SUMMARY_ZH if lang == "zh" else _SUMMARY_EN
    template = templates.get(category, templates["Other"])
    if lang == "zh":
        name_part = f"「{name}」" if name else ""
    else:
        name_part = f" {name}" if name else ""
    return template.format(name=name_part)


def tags_for(post: Bookmark, category: str) -> list[str]:
    slug = _SLUGS.get(category) or _slugify(category)
    haystack = post.text_for_model.lower()
    tags = [slug]
    for needle, tag in _KEYWORDS:
        if needle in haystack and tag not in tags:
            tags.append(tag)
        if len(tags) >= 4:
            break
    return tags


def guess_name(text: str) -> str | None:
    """Pick a short project name, including a pair like 'Starling Notes'."""
    for match in _NAME_RE.finditer(text):
        parts = match.group(0).split()
        if parts[0] in _NAME_SKIP or parts[0].lower() in _NAME_STOP:
            continue
        if len(parts) == 2 and parts[1] not in _NAME_SKIP:
            return f"{parts[0]} {parts[1]}"
        return parts[0]
    return None


def _slugify(category: str) -> str:
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", category.lower()).strip("-")
    return slug or "topic"
