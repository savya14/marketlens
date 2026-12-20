"""Cache headers of the public reads (spec read-api.md 4, "Caching")."""

import hashlib

from fastapi import Response

PUBLIC_MAX_AGE = 300  # new filings arrive once a night; five minutes is never noticeably stale
SECTION_MAX_AGE = 86_400  # filed text never changes for a given parser version
CACHE_CONTROL = "public, max-age={}"


def cache_publicly(response: Response) -> None:
    """Route dependency: let browsers and proxies keep a successful answer for five minutes.

    FastAPI copies the headers set here onto the answer only when the route returns normally, so
    a problem response never carries them.
    """
    response.headers["Cache-Control"] = CACHE_CONTROL.format(PUBLIC_MAX_AGE)


def strong_etag(*parts: object) -> str:
    """A quoted entity tag over everything that decides the body.

    The parts are joined with a separator none of them contains, then hashed, so the header has
    a fixed length and no character that would need escaping.
    """
    joined = "\x1f".join(str(part) for part in parts)
    return f'"{hashlib.sha256(joined.encode()).hexdigest()[:32]}"'


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    """Whether the client already has this version (RFC 9110 13.1.2).

    `If-None-Match` is `*` or a list of tags and is compared weakly: a proxy that compresses a
    response may mark its tag `W/`, and the text behind it is still the same.
    """
    if if_none_match is None:
        return False
    tags = [tag.strip().removeprefix("W/") for tag in if_none_match.split(",")]
    return "*" in tags or etag in tags
