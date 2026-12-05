from bookmark_organizer.envfile import parse_dotenv


def test_parse_dotenv_ignores_comments_quotes_and_export():
    text = """
# comment
XAI_MODEL=grok-4.7

export XAI_BASE_URL="https://api.x.ai/v1"
EMPTY=
BOOKMARK_LANG='zh'
not a pair
"""
    assert parse_dotenv(text) == {
        "XAI_MODEL": "grok-4.7",
        "XAI_BASE_URL": "https://api.x.ai/v1",
        "BOOKMARK_LANG": "zh",
    }
