import re

from src.config import TOKEN_URL_PATTERN

TOKEN_URL_RE = re.compile(TOKEN_URL_PATTERN, re.IGNORECASE)


def test_token_url_regex():
    body = (
        "Hello CARLOS, click "
        "https://account.mypaymentvault.com/token/97A2A0206663491199B1579B68BE3A31"
    )
    m = TOKEN_URL_RE.search(body)
    assert m is not None
    assert m.group(0).endswith("97A2A0206663491199B1579B68BE3A31")


def test_token_url_case_insensitive():
    url = "https://account.mypaymentvault.com/token/abc123def456"
    assert TOKEN_URL_RE.search(url)
