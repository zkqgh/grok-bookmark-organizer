"""Render an organized list as Markdown or JSON."""

import json
import re
from datetime import timezone

from bookmark_organizer.models import OrganizeResult, OrganizedItem

_HANDLE_RE = re.compile(r"[A-Za-z0-9_]{1,30}")

_STRINGS = {
    "zh": {
        "title": "X 书签整理",
        "intro_mock": (
            "本地试跑（`--dry-run`）：分类和一句话摘要来自关键词模拟器，没有请求 Grok。"
            "去掉该参数并设置 `XAI_API_KEY` 后，同一份版式会由 Grok 填写。"
        ),
        "intro_live": "由 Grok（xAI API）整理。每条包含一句话摘要、作者、原帖链接和标签。",
        "field": "字段",
        "value": "值",
        "count": "条数",
        "model": "模型",
        "language": "语言",
        "generated": "生成时间",
        "cache_hits": "缓存命中",
        "lang_name": "中文",
        "stats": "分类统计",
        "category": "分类",
        "items": "数量",
        "author": "作者",
        "post": "原帖",
        "project": "项目",
        "tags": "标签",
        "when": "时间",
        "original": "原文",
        "empty": "没有可整理的书签。",
        "colon": "：",
    },
    "en": {
        "title": "X Bookmarks, organized",
        "intro_mock": (
            "Dry run (`--dry-run`): categories and one-sentence summaries come from the "
            "local keyword mock. No Grok request was sent. Drop the flag and set "
            "`XAI_API_KEY` to fill this same layout with Grok."
        ),
        "intro_live": (
            "Organized by Grok (xAI API). Each item has a one-sentence summary, "
            "the author, the post link, and tags."
        ),
        "field": "Field",
        "value": "Value",
        "count": "Bookmarks",
        "model": "Model",
        "language": "Language",
        "generated": "Generated",
        "cache_hits": "Cache hits",
        "lang_name": "English",
        "stats": "By category",
        "category": "Category",
        "items": "Count",
        "author": "Author",
        "post": "Post",
        "project": "Project",
        "tags": "Tags",
        "when": "Saved",
        "original": "Text",
        "empty": "No bookmarks to organize.",
        "colon": ": ",
    },
}


def render(result: OrganizeResult, fmt: str) -> str:
    if fmt == "json":
        return render_json(result)
    return render_markdown(result)


def render_markdown(result: OrganizeResult) -> str:
    text = _STRINGS["zh"] if result.lang == "zh" else _STRINGS["en"]
    if result.lang not in _STRINGS and result.lang != "zh":
        text = dict(_STRINGS["en"])
        text["lang_name"] = result.lang
    lines: list[str] = [
        f"# {text['title']}",
        "",
        text["intro_mock"] if result.dry_run else text["intro_live"],
        "",
        f"| {text['field']} | {text['value']} |",
        "| --- | --- |",
        f"| {text['count']} | {len(result.items)} |",
        f"| {text['model']} | {_cell(result.model)} |",
        f"| {text['language']} | {_cell(text['lang_name'])} |",
        f"| {text['generated']} | {_format_generated(result)} |",
        f"| {text['cache_hits']} | {result.cache_hits} |",
        "",
        f"## {text['stats']}",
        "",
        f"| {text['category']} | {text['items']} |",
        "| --- | --- |",
    ]
    for name, count in category_counts(result):
        lines.append(f"| {_cell(name)} | {count} |")
    lines.append("")
    if not result.items:
        lines.append(text["empty"])
        return "\n".join(lines).rstrip() + "\n"
    grouped: dict[str, list[tuple[int, OrganizedItem]]] = {}
    for name, _count in category_counts(result):
        grouped[name] = []
    for index, item in enumerate(result.items, start=1):
        grouped.setdefault(item.classification.category, []).append((index, item))
    # Number inside each category, in the original input order.
    for name, _count in category_counts(result):
        entries = grouped.get(name) or []
        if not entries:
            continue
        lines.append(f"## {_cell(name)}")
        lines.append("")
        for local_index, (_global, item) in enumerate(entries, start=1):
            lines.extend(_item_lines(item, local_index, text))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_json(result: OrganizeResult) -> str:
    counts = [{"category": name, "count": count} for name, count in category_counts(result)]
    payload = {
        "generated_at": _format_generated(result),
        "model": result.model,
        "engine": "mock" if result.dry_run else "grok",
        "lang": result.lang,
        "dry_run": result.dry_run,
        "cache_hits": result.cache_hits,
        "total": len(result.items),
        "stats": counts,
        "items": [
            {
                "id": item.bookmark.id,
                "category": item.classification.category,
                "tags": item.classification.tags,
                "summary": item.classification.summary,
                "project_url": item.classification.project_url,
                "author": item.bookmark.author,
                "url": item.bookmark.url,
                "text": item.bookmark.text,
                "created_at": item.bookmark.created_at,
                "from_cache": item.from_cache,
            }
            for item in result.items
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def category_counts(result: OrganizeResult) -> list[tuple[str, int]]:
    counts = {name: 0 for name in result.categories}
    extras: list[str] = []
    for item in result.items:
        name = item.classification.category
        if name not in counts:
            counts[name] = 0
            extras.append(name)
        counts[name] += 1
    return [(name, counts[name]) for name in list(result.categories) + extras]


def _item_lines(item: OrganizedItem, index: int, text: dict[str, str]) -> list[str]:
    author = item.bookmark.author
    colon = text["colon"]
    lines = [
        f"### {index}. {_author_heading(author)}",
        "",
        "> " + _one_line(item.classification.summary),
        "",
        f"- {text['author']}{colon}{_author_value(author)}",
        f"- {text['post']}{colon}<{item.bookmark.url}>",
    ]
    project = item.classification.project_url
    if project:
        lines.append(f"- {text['project']}{colon}<{project}>")
    tags = " ".join(f"`{tag}`" for tag in item.classification.tags)
    lines.append(f"- {text['tags']}{colon}{tags}")
    saved = _short_date(item.bookmark.created_at)
    if saved:
        lines.append(f"- {text['when']}{colon}{saved}")
    lines.append(f"- {text['original']}{colon}{_one_line(item.bookmark.text)}")
    return lines


def _author_heading(author: str) -> str:
    if _HANDLE_RE.fullmatch(author):
        return f"@{author}"
    return author


def _author_value(author: str) -> str:
    if _HANDLE_RE.fullmatch(author):
        return f"[@{author}](https://x.com/{author})"
    return author


def _cell(value: str) -> str:
    return " ".join(value.replace("|", "\\|").split())


def _one_line(value: str) -> str:
    return " ".join(value.split())


def _short_date(value: str) -> str:
    if len(value) >= 10 and value[4] == "-" and value[7] == "-":
        return value[:10]
    return value.strip()


def _format_generated(result: OrganizeResult) -> str:
    moment = result.generated_at
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    return moment.strftime("%Y-%m-%d %H:%M UTC")
