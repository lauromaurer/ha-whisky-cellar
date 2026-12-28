"""Fetches product pictures from the web: the pictures on a page, or one picture.

The addresses come from a web search or are typed by the user, so nothing here may reach into the
home network, and sizes and times are limited.
"""

import asyncio
import html
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx2

MAX_PAGE_BYTES = 4 * 1024 * 1024
MAX_PICTURE_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 5
TIMEOUT_SECONDS = 15.0
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; personal home inventory)", "Accept": "*/*"}
_PICTURE = r"\.(?:png|jpe?g|webp)"
_NO_PRODUCT = re.compile(r"(?:^|[/_-])(?:apple-touch|favicon|icons?|ios|logo|sprite|flag)(?=[-_./\d]|$)", re.I)

Resolver = Callable[[str], Awaitable[list[str]]]


class WebError(ValueError):
    """The address cannot be used: not public, not reachable, too large."""


@dataclass(frozen=True)
class Fetched:
    url: str  # after redirects
    content_type: str
    data: bytes


async def resolve(host: str) -> list[str]:
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as err:
        raise WebError(f"unknown host {host}") from err
    return [str(entry[4][0]) for entry in found]


class Web:
    def __init__(self, transport: httpx2.AsyncBaseTransport | None = None, resolver: Resolver = resolve) -> None:
        self._transport = transport
        self._resolve = resolver

    async def _check(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
            raise WebError("not a web address")
        addresses = await self._resolve(parts.hostname)
        if not addresses or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
            raise WebError("not a public address")

    async def get(self, url: str, limit: int) -> Fetched:
        try:
            async with httpx2.AsyncClient(
                transport=self._transport, headers=_HEADERS, timeout=TIMEOUT_SECONDS, follow_redirects=False
            ) as client:
                for _ in range(MAX_REDIRECTS + 1):
                    await self._check(url)  # every step: a public page may point into the home network
                    async with client.stream("GET", url) as response:
                        if response.is_redirect:
                            url = urljoin(url, response.headers.get("location", ""))
                            continue
                        if response.status_code != 200:
                            raise WebError(f"HTTP {response.status_code}")
                        data = b""
                        async for chunk in response.aiter_bytes():
                            data += chunk
                            if len(data) > limit:
                                raise WebError("too large")
                        return Fetched(url, response.headers.get("content-type", ""), data)
        except (httpx2.HTTPError, httpx2.InvalidURL, UnicodeError) as err:
            raise WebError(f"cannot load: {err!r}") from err
        raise WebError("too many redirects")

    async def picture(self, url: str) -> bytes:
        return (await self.get(url, MAX_PICTURE_BYTES)).data


def words_of(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.casefold()) if len(w) > 1]


def _width_asked(url: str) -> int:
    query = parse_qs(urlsplit(url).query)
    sizes = [int(v) for name in ("width", "w", "height", "h") for v in query.get(name, []) if v.isdigit()]
    return max(sizes, default=0)


def links_on(page: str, base: str, words: list[str], most: int = 2) -> list[str]:
    """Pages of the same site named like the whisky, from the start page of a distillery to its product."""
    here = urlsplit(base)
    scores: dict[str, int] = {}
    for address in re.findall(r"<a\b[^>]*?href=[\"']([^\"'#\s]+)", html.unescape(page), re.I):
        try:
            url = urljoin(base, address)
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme not in ("http", "https") or parts.netloc != here.netloc or parts.path == here.path:
            continue
        named = words_of(parts.path)
        hits = sum(1 for word in dict.fromkeys(words) if any(word in name for name in named))
        # The age or the edition must be in the name, not only the distillery.
        if hits >= min(2, len(set(words))):
            scores[url] = hits
    return sorted(scores, key=lambda url: (-scores[url], len(url)))[:most]


def pictures_on(page: str, base: str, words: list[str], most: int = 8) -> list[str]:
    """Addresses of the pictures on a page: those named like the whisky first, each in its largest size."""
    text = html.unescape(page).replace("\\/", "/").replace("\\u002F", "/")
    main = [
        found.group(1)
        for tag in re.findall(r"<meta[^>]+>", text)
        if re.search(r"(?:og|twitter):image[\"']", tag) and (found := re.search(r"content=[\"']([^\"']+)", tag))
    ]
    loose = re.findall(rf"(?:https?:)?//[^\s\"'<>()\\]+?{_PICTURE}(?:\?[^\s\"'<>()\\]*)?", text, re.I)
    loose += re.findall(rf"(?:src|content|href)=[\"']([^\"'\s]+?{_PICTURE}[^\"'\s]*)[\"']", text, re.I)

    sizes: dict[str, list[str]] = {}
    for address in main + loose:
        try:
            url = urljoin(base, address.strip())
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme not in ("http", "https") or _NO_PRODUCT.search(parts.path):
            continue
        # Shops offer every picture in many sizes: ?width=320, or -150x150 in the name.
        name = re.sub(rf"-\d+x\d+(?={_PICTURE}$)", "", parts.path, flags=re.I)
        sizes.setdefault(parts.netloc + name, []).append(url)

    def largest(urls: list[str]) -> str:
        # Adobe's shop system draws its pictures in any size asked for.
        urls = [re.sub(r"\.thumb\.\d+\.\d+\.", ".thumb.1280.1280.", u) for u in urls]
        plain = [u for u in urls if not re.search(rf"-\d+x\d+{_PICTURE}", u, re.I)] or urls
        return max(plain, key=lambda u: (not urlsplit(u).query, _width_asked(u)))

    first = {urljoin(base, m) for m in main}

    def score(urls: list[str]) -> int:
        name = " ".join(words_of(urlsplit(urls[0]).path.rsplit("/", 1)[-1]))
        hits = sum(1 for word in dict.fromkeys(words) if word in name)
        return 2 * hits + 3 * any(u in first for u in urls) + ("bottle" in name or "flasche" in name)

    return [largest(urls) for urls in sorted(sizes.values(), key=score, reverse=True)[:most]]
