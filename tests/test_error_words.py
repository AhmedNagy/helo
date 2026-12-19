"""R25: every refusal the server can send has words in the app, so nobody reads English where they chose German or Arabic."""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
GENERIC = {"refused"}  # a code without words of its own: the app shows the server's message


def codes_in_server() -> set[str]:
    found = set()
    for path in (ROOT / "helo" / "app").glob("*.py"):
        text = path.read_text()
        found |= set(re.findall(r"(?:Refused|NotFound)\((?:f?\"(?:[^\"\\\\]|\\\\.)*\"|f?'[^']*'), \"([a-z_]+)\"", text))
        found |= set(re.findall(r'code: str = "([a-z_]+)"', text))
        found |= set(re.findall(r'^\s+code = "([a-z_]+)"', text, re.M))
        found |= set(re.findall(r'super\(\).__init__\([^)]*?, "([a-z_]+)"', text))
    return found - GENERIC


def words_in_app(language: str) -> set[str]:
    text = (ROOT / "web" / "src" / "i18n" / f"{language}.ts").read_text()
    block = text[text.index("\n  errors: {"):]
    block = block[: block.index("\n  }")]
    return set(re.findall(r"^\s{4}([a-z_]+):", block, re.M))


def test_every_code_the_server_sends_has_words_in_all_three_languages():
    codes = codes_in_server()
    assert len(codes) > 30  # the search itself works
    for language in ("en", "de", "ar"):
        assert codes - words_in_app(language) == set(), language
