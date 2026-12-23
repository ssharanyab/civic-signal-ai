"""Reads pages from Indian government websites, and nothing else."""

import re
import ssl
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx
import truststore
from bs4 import BeautifulSoup

USER_AGENT = "CivicSignalBot/0.1"
# Only government bodies can register these domains.
OFFICIAL_SUFFIXES = (".gov.in", ".nic.in")
MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5
CACHE_SECONDS = 3600


class PageError(Exception):
    pass


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    text: str
    links: dict[str, str]  # address -> link text
    checked_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def official_url(url: str) -> str:
    """Return a clean https address on an official site, or raise PageError."""
    try:
        parts = urlsplit(url.strip())
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError as error:
        raise PageError("That is not a valid address.") from error
    if parts.scheme not in {"http", "https"} or parts.username or parts.password:
        raise PageError("Only normal web addresses are allowed.")
    if port not in {None, 80, 443} or not host.endswith(OFFICIAL_SUFFIXES):
        raise PageError("Only official .gov.in and .nic.in websites are allowed.")
    path = parts.path.replace(" ", "%20") or "/"
    return urlunsplit(("https", host, path, parts.query, ""))


class OfficialWeb:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        # The operating system's certificate store. Checks are never switched off.
        context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self._options = {"timeout": 15, "headers": {"User-Agent": USER_AGENT}}
        self._options |= {"transport": transport} if transport else {"verify": context}
        self._pages: dict[str, tuple[float, Page]] = {}
        self._robots: dict[str, tuple[float, RobotFileParser]] = {}

    async def read(self, url: str) -> Page:
        url = official_url(url)
        cached = self._pages.get(url)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        try:
            async with httpx.AsyncClient(**self._options) as client:
                final_url, html = await self._fetch(client, url)
        except httpx.HTTPError as error:
            raise PageError(f"The site did not respond ({type(error).__name__}).") from error
        page = parse_page(final_url, html)
        self._pages[url] = (time.monotonic(), page)
        return page

    async def _fetch(self, client: httpx.AsyncClient, url: str) -> tuple[str, bytes]:
        for _ in range(MAX_REDIRECTS):
            if not await self._robots_allow(client, url):
                raise PageError("The site asks automated tools not to read this page.")
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    # Check every hop, so an official page cannot send us elsewhere.
                    url = official_url(urljoin(url, response.headers["location"]))
                    continue
                if response.status_code != 200:
                    raise PageError(f"The site answered with error {response.status_code}.")
                if "html" not in response.headers.get("content-type", ""):
                    raise PageError("This is not a web page.")
                body = b""
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise PageError("The page is too large.")
                return url, body
        raise PageError("Too many redirects.")

    async def _robots_allow(self, client: httpx.AsyncClient, url: str) -> bool:
        origin = "https://" + (urlsplit(url).hostname or "")
        cached = self._robots.get(origin)
        if cached is None or time.monotonic() - cached[0] > CACHE_SECONDS:
            response = await client.get(origin + "/robots.txt")
            rules = RobotFileParser()
            if response.status_code == 200:
                rules.parse(response.text[:100_000].splitlines())
            elif response.status_code >= 500:
                rules.disallow_all = True
            else:
                rules.allow_all = True
            cached = (time.monotonic(), rules)
            self._robots[origin] = cached
        return cached[1].can_fetch(USER_AGENT, url)


def parse_page(url: str, html: bytes) -> Page:
    soup = BeautifulSoup(html, "html.parser")
    title = clean(soup.title.get_text(" ")) if soup.title else ""
    links = {}
    for tag in soup.find_all("a", href=True):
        try:
            address = official_url(urljoin(url, tag["href"].strip()))
        except (PageError, ValueError):
            continue
        links.setdefault(address, clean(tag.get_text(" "))[:80])
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return Page(url=url, title=title, text=clean(soup.get_text(" ")), links=links)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
