"""Command line: python -m bookmark_organizer organize bookmarks.json -o out.md"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from bookmark_organizer import __version__
from bookmark_organizer.bookmarks import dump_bookmarks, load_bookmarks
from bookmark_organizer.cache import FileCache
from bookmark_organizer.categories import DEFAULT_CATEGORIES, parse_categories
from bookmark_organizer.envfile import load_dotenv
from bookmark_organizer.errors import AppError
from bookmark_organizer.grok import DEFAULT_BASE_URL, DEFAULT_MODEL, GrokClient
from bookmark_organizer.mock_grok import MockClassifier
from bookmark_organizer.organize import organize
from bookmark_organizer.render import render
from bookmark_organizer.x_api import X_API_BASE, fetch_bookmarks


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bookmark_organizer",
        description="Organize X bookmarks into topics with Grok (xAI).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"bookmark_organizer {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    organize_parser = sub.add_parser(
        "organize",
        help="Classify bookmarks and write Markdown or JSON.",
    )
    organize_parser.add_argument(
        "input",
        nargs="?",
        help="Bookmarks JSON file. Omit this when using --from-api.",
    )
    organize_parser.add_argument(
        "-o",
        "--output",
        help="Output file. Prints to stdout when omitted.",
    )
    organize_parser.add_argument(
        "--format",
        choices=("markdown", "md", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    organize_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Classify locally with the keyword mock. No API key and no Grok call.",
    )
    organize_parser.add_argument(
        "--mock",
        action="store_true",
        help="Alias of --dry-run.",
    )
    organize_parser.add_argument(
        "--lang",
        help="Summary language. Default: zh, or BOOKMARK_LANG. Use en for English.",
    )
    organize_parser.add_argument(
        "--model",
        help=f"Grok model id. Default: {DEFAULT_MODEL}, or XAI_MODEL.",
    )
    organize_parser.add_argument(
        "--categories",
        help="Comma-separated categories. Default: the built-in six topics.",
    )
    organize_parser.add_argument(
        "--batch-size",
        type=int,
        default=8,
        help="How many posts to send in one Grok request (default: 8).",
    )
    organize_parser.add_argument(
        "--cache",
        default=".bookmark_organizer_cache.json",
        help="Cache file so re-runs skip posts already classified (default: .bookmark_organizer_cache.json).",
    )
    organize_parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Do not read or write the cache.",
    )
    organize_parser.add_argument(
        "--retries",
        type=int,
        default=2,
        help="Extra attempts after a rate limit or invalid model JSON (default: 2).",
    )
    organize_parser.add_argument(
        "--timeout",
        type=float,
        default=60,
        help="Seconds to wait for one HTTP request (default: 60).",
    )
    organize_parser.add_argument(
        "--from-api",
        action="store_true",
        help="Fetch bookmarks from X API v2 instead of a file.",
    )
    organize_parser.add_argument(
        "--user-id",
        help="Numeric X user id. Omit to call GET /2/users/me with the token.",
    )
    organize_parser.add_argument(
        "--max-posts",
        type=int,
        default=100,
        help="Maximum bookmarks to pull when using --from-api (default: 100).",
    )
    organize_parser.add_argument(
        "--save-raw",
        help="With --from-api, also write the normalized JSON to this path.",
    )
    organize_parser.add_argument(
        "--generated-at",
        help="ISO-8601 timestamp for the report header, for reproducible demos.",
    )
    organize_parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print errors.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        load_dotenv()
        if args.command == "organize":
            run_organize(args)
        return 0
    except AppError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def run_organize(args: argparse.Namespace) -> None:
    _check_limits(args)
    categories = _categories(args)
    lang = _lang(args)
    model_name = _model_name(args)
    dry_run = bool(args.dry_run or args.mock)
    posts = _load_posts(args)
    if not posts:
        raise AppError("No bookmarks found in the input.")

    if dry_run:
        classifier = MockClassifier()
        model_for_run = "mock"
    else:
        api_key = os.environ.get("XAI_API_KEY", "")
        classifier = GrokClient(
            api_key=api_key,
            model=model_name,
            base_url=_base_url(),
            timeout=args.timeout,
            max_retries=args.retries,
        )
        model_for_run = model_name

    cache = None if args.no_cache else FileCache(args.cache)

    def log(message: str) -> None:
        if not args.quiet:
            print(message, file=sys.stderr)

    if not args.quiet:
        log(f"Loaded {len(posts)} bookmarks.")
    result = organize(
        posts,
        classifier=classifier,
        cache=cache,
        categories=categories,
        lang=lang,
        model=model_for_run,
        batch_size=args.batch_size,
        dry_run=dry_run,
        now=_generated_at(args.generated_at),
        log=log if not args.quiet else None,
    )
    fmt = "json" if args.format == "json" else "markdown"
    text = render(result, fmt)
    _write_output(text, args.output)
    if not args.quiet:
        sent = len(posts) - result.cache_hits
        where = args.output or "stdout"
        print(
            f"Done. {len(posts)} bookmarks, {result.cache_hits} from cache, "
            f"{sent} classified. Wrote {where}.",
            file=sys.stderr,
        )


def _load_posts(args: argparse.Namespace):
    if args.from_api and args.input:
        raise AppError("Pass either a JSON file or --from-api, not both.")
    if args.from_api:
        if args.max_posts < 1 or args.max_posts > 5000:
            raise AppError("--max-posts must be between 1 and 5000.")
        token = os.environ.get("X_USER_ACCESS_TOKEN") or os.environ.get("X_BEARER") or ""
        posts = fetch_bookmarks(
            token,
            user_id=args.user_id,
            max_posts=args.max_posts,
            base_url=os.environ.get("X_API_BASE", X_API_BASE),
            timeout=args.timeout,
            max_retries=args.retries,
        )
        if args.save_raw:
            dump_bookmarks(posts, args.save_raw)
        return posts
    if not args.input:
        raise AppError("Pass a bookmarks JSON file, or use --from-api.")
    return load_bookmarks(args.input)


def _categories(args: argparse.Namespace) -> list[str]:
    if args.categories:
        return parse_categories(args.categories)
    env_value = os.environ.get("BOOKMARK_CATEGORIES", "").strip()
    if env_value:
        return parse_categories(env_value)
    return list(DEFAULT_CATEGORIES)


def _lang(args: argparse.Namespace) -> str:
    lang = (args.lang or os.environ.get("BOOKMARK_LANG") or "zh").strip()
    if not lang or len(lang) > 16 or any(char.isspace() for char in lang):
        raise AppError("Language must be a short code such as zh or en.")
    return lang


def _model_name(args: argparse.Namespace) -> str:
    model = (args.model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL).strip()
    if not model or any(char.isspace() for char in model):
        raise AppError(f"Model name looks wrong ({model!r}). Example: {DEFAULT_MODEL}")
    return model


def _base_url() -> str:
    base = (os.environ.get("XAI_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise AppError("XAI_BASE_URL must start with https://")
    return base


def _generated_at(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise AppError(
            "--generated-at must be ISO-8601, for example 2026-12-05T12:00:00Z"
        ) from exc
    return moment


def _check_limits(args: argparse.Namespace) -> None:
    if args.batch_size < 1:
        raise AppError("--batch-size must be at least 1.")
    if args.retries < 0:
        raise AppError("--retries must be 0 or more.")
    if args.timeout <= 0:
        raise AppError("--timeout must be greater than 0.")


def _write_output(text: str, output: str | None) -> None:
    if not output:
        try:
            sys.stdout.write(text)
        except BrokenPipeError:
            return
        return
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
