import json

import pytest

from bookmark_organizer.categories import DEFAULT_CATEGORIES, coerce_category
from bookmark_organizer.errors import AppError
from bookmark_organizer.grok import (
    GrokClient,
    build_messages,
    classifications_from_payload,
    extract_json_object,
)
from bookmark_organizer.models import Bookmark

CATEGORIES = list(DEFAULT_CATEGORIES)


def _post(text: str = "A fictional note.", post_id: str = "1") -> Bookmark:
    return Bookmark(
        id=post_id,
        author="fictional_demo",
        text=text,
        url=f"https://x.com/fictional_demo/status/{post_id}",
        created_at="2026-01-01T00:00:00Z",
    )


def _chat(content: str) -> str:
    return json.dumps({"choices": [{"message": {"content": content}}]})


def _items(post_id: str = "1", **overrides) -> str:
    item = {
        "id": post_id,
        "category": "Other",
        "tags": ["note"],
        "summary": "A one-sentence summary.",
        "project_url": None,
    }
    item.update(overrides)
    return json.dumps({"items": [item]})


def test_extract_json_from_fence_and_from_prose():
    assert extract_json_object('```json\n{"items": []}\n```') == {"items": []}
    assert extract_json_object('Sure\n{"items": [1]}\nThanks') == {"items": [1]}
    with pytest.raises(AppError):
        extract_json_object("no json here")


def test_prompt_asks_for_chinese_and_carries_ids():
    messages = build_messages([_post("hello", "42")], CATEGORIES, "zh")
    assert messages[0]["role"] == "system"
    user = messages[1]["content"]
    assert "Simplified Chinese" in user
    assert "42" in user
    assert "AI coding tools" in user
    assert "untrusted data" in messages[0]["content"]


def test_unknown_category_and_invented_link_are_cleaned():
    post = _post("See https://github.com/example-org/lintfox for the demo.")
    found = classifications_from_payload(
        {
            "items": [
                {
                    "id": "1",
                    "category": "not-a-real-topic",
                    "tags": "Python, Python, #Demo",
                    "summary": "  Kept this sentence.  ",
                    "project_url": "https://github.com/example-org/lintfox",
                }
            ]
        },
        [post],
        CATEGORIES,
        "en",
    )
    assert found[0].category == "Other"
    assert found[0].tags == ["python", "demo"]
    assert found[0].summary == "Kept this sentence."
    assert found[0].project_url == "https://github.com/example-org/lintfox"

    invented = classifications_from_payload(
        {
            "items": [
                {
                    "id": "1",
                    "category": "Other",
                    "tags": ["note"],
                    "summary": "No link in the post.",
                    "project_url": "https://github.com/example-org/not-in-the-post",
                }
            ]
        },
        [_post("no link here")],
        CATEGORIES,
        "en",
    )
    assert invented[0].project_url is None


def test_retries_invalid_json_then_accepts_the_next_reply():
    calls = []

    def send(method, url, headers, body, timeout):
        calls.append(json.loads(body))
        assert headers["Authorization"] == "Bearer test-key"
        assert url == "https://api.x.ai/v1/chat/completions"
        if len(calls) == 1:
            return 200, {}, _chat("not json at all")
        return 200, {}, _chat(_items())

    client = GrokClient(api_key="test-key", send=send, sleep=lambda _seconds: None, max_retries=2)
    result = client.classify_batch([_post()], CATEGORIES, "en")
    assert len(calls) == 2
    assert result[0].id == "1"
    assert result[0].summary == "A one-sentence summary."
    assert calls[0]["model"] == "grok-4.7"
    assert calls[0]["response_format"] == {"type": "json_object"}
    # Temperature is omitted on purpose for Grok 4.x.
    assert "temperature" not in calls[0]


def test_retries_http_429_using_retry_after():
    calls = {"n": 0}
    slept = []

    def send(method, url, headers, body, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return 429, {"Retry-After": "0"}, "slow down"
        return 200, {}, _chat(_items())

    client = GrokClient(
        api_key="test-key",
        send=send,
        sleep=slept.append,
        max_retries=2,
    )
    result = client.classify_batch([_post()], CATEGORIES, "zh")
    assert result[0].category == "Other"
    assert calls["n"] == 2
    assert slept == [0.0]


def test_unauthorized_is_not_retried():
    calls = {"n": 0}

    def send(method, url, headers, body, timeout):
        calls["n"] += 1
        return 401, {}, '{"error":"bad key"}'

    client = GrokClient(api_key="test-key", send=send, sleep=lambda _seconds: None)
    with pytest.raises(AppError, match="XAI_API_KEY"):
        client.classify_batch([_post()], CATEGORIES, "en")
    assert calls["n"] == 1


def test_falls_back_when_json_mode_is_rejected():
    bodies = []

    def send(method, url, headers, body, timeout):
        payload = json.loads(body)
        bodies.append(payload)
        if "response_format" in payload:
            return 400, {}, '{"error":"response_format is not supported"}'
        return 200, {}, _chat(_items(summary="Plain text mode worked."))

    client = GrokClient(api_key="test-key", send=send, sleep=lambda _seconds: None)
    result = client.classify_batch([_post()], CATEGORIES, "en")
    assert result[0].summary == "Plain text mode worked."
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]


def test_coerce_category_is_case_insensitive():
    assert coerce_category("tutorials", CATEGORIES) == "Tutorials"
    assert coerce_category("nope", CATEGORIES) == "Other"


def test_missing_key_is_an_error():
    with pytest.raises(AppError, match="XAI_API_KEY"):
        GrokClient(api_key="  ")
