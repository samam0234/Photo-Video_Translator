"""웹 언어 학습용 안전한 페이지 읽기.

운영자가 허용한 도메인만 방문한다. 다음을 지킨다.
- http/https 만, 허용 목록 도메인(또는 그 하위 도메인)만
- 사설·루프백·링크로컬 등 공인 인터넷이 아닌 주소로 풀리는 호스트는 거부 (SSRF 방지)
- 리다이렉트는 직접 따라가며 매 단계 다시 검사 (최대 3번)
- robots.txt 준수, 같은 사이트 요청 사이 최소 간격(기본 2초, robots 의 Crawl-delay 가 더 길면 그 값)
- 응답 크기 2MB, 제한 시간 15초, HTML·일반 텍스트만

웹 요청의 제한 시간은 LLM 무제한 규칙과 무관하다 (외부 사이트가 응답하지 않을 때 작업이 멈추지 않게 함).
페이지 원문은 저장하지 않는다. 학습 단계에서 표현만 뽑아 쓰고 버린다.
"""
import asyncio
import ipaddress
import os
import re
import socket
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

# 일부 사이트(예: 위키백과)는 연락처가 없는 자동 수집기를 막는다. 운영자가 CRAWLER_CONTACT 에 연락처 URL/메일을 넣는다.
_CONTACT = os.getenv("CRAWLER_CONTACT", "").strip()
USER_AGENT = "PVT-LanguageLearner/0.1 (language study for translation; respects robots.txt" + (f"; {_CONTACT}" if _CONTACT else "") + ")"
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_SEC = 15.0
MIN_DELAY_SEC = 2.0
MAX_DELAY_SEC = 30.0
MAX_REDIRECTS = 3

_DOMAIN = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$")


class FetchError(Exception):
    """이 페이지는 건너뛴다 (학습 작업 전체는 계속)."""


def normalize_domain(raw: str) -> str:
    """'https://Ko.Wikipedia.org/wiki/x' → 'ko.wikipedia.org'. IP 주소·잘못된 이름은 거부."""
    text = (raw or "").strip().lower()
    if "://" in text:
        text = urlsplit(text).hostname or ""
    text = text.split("/")[0].split(":")[0].strip(".")
    if text.startswith("www."):
        text = text[4:]
    try:
        ipaddress.ip_address(text)
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip:
        raise ValueError("IP 주소는 등록할 수 없습니다. 도메인 이름을 입력하세요.")
    if not _DOMAIN.match(text) or text.endswith(".localhost") or text in ("localhost",):
        raise ValueError(f"올바른 도메인이 아닙니다: {raw}")
    return text


def host_allowed(host: str | None, domains: list[str]) -> bool:
    if not host:
        return False
    host = host.lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return any(host == d or host.endswith("." + d) for d in domains)


def clean_url(url: str) -> str:
    """조각(#...)을 지우고 형식을 맞춘다."""
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", parts.query, ""))


async def _check_public(host: str, port: int):
    """호스트가 공인 주소로만 풀리는지 확인한다."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise FetchError(f"주소를 찾을 수 없습니다: {host}") from exc
    if not infos:
        raise FetchError(f"주소를 찾을 수 없습니다: {host}")
    for info in infos:
        addr = ipaddress.ip_address(info[4][0])
        if not addr.is_global:
            raise FetchError(f"공인 인터넷 주소가 아니어서 거부했습니다: {host}")


@dataclass
class Page:
    url: str
    title: str
    text: str
    lang: str | None
    links: list[str] = field(default_factory=list)


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer", "form", "button", "select"}
    BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "section", "article", "blockquote", "dd", "dt"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self.title = ""
        self.lang: str | None = None
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html" and a.get("lang"):
            self.lang = a["lang"].split("-")[0].lower()
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self._skip += 1
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_page(url: str, html: str) -> Page:
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # 깨진 HTML 도 읽은 만큼은 쓴다
        pass
    lines = [re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).split("\n")]
    text = "\n".join(line for line in lines if len(line) >= 2)
    links: list[str] = []
    for href in parser.links:
        if href.startswith(("mailto:", "javascript:", "tel:", "#")):
            continue
        absolute = clean_url(urljoin(url, href))
        if absolute.startswith(("http://", "https://")) and absolute not in links:
            links.append(absolute)
    return Page(url=url, title=re.sub(r"\s+", " ", parser.title).strip(), text=text, lang=parser.lang, links=links)


_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?([A-Za-z0-9_\-]+)""", re.I)


def decode_body(body: bytes, content_type: str) -> str:
    """글자 인코딩: HTTP 헤더 → HTML <meta charset> → UTF-8 순서 (Shift_JIS·EUC-KR 페이지 대응)."""
    candidates = []
    m = re.search(r"charset=([A-Za-z0-9_\-]+)", content_type)
    if m:
        candidates.append(m.group(1))
    m = _META_CHARSET.search(body[:4096])
    if m:
        candidates.append(m.group(1).decode("ascii", "ignore"))
    candidates.append("utf-8")
    for enc in candidates:
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


class SafeFetcher:
    """한 학습 작업 동안 쓰는 페이지 읽기 도구 (robots.txt·요청 간격을 기억한다)."""

    def __init__(self, domains: list[str]):
        self.domains = domains
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last: dict[str, float] = {}
        self._client = httpx.AsyncClient(
            timeout=TIMEOUT_SEC,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"},
        )

    async def close(self):
        await self._client.aclose()

    def _check_url(self, url: str) -> tuple[str, int]:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise FetchError(f"http/https 주소만 읽습니다: {url}")
        if parts.username or parts.password:
            raise FetchError("주소에 계정 정보가 들어 있어 거부했습니다.")
        if not host_allowed(parts.hostname, self.domains):
            raise FetchError(f"허용 목록에 없는 사이트입니다: {parts.hostname}")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        if port not in (80, 443):
            raise FetchError("표준 포트(80/443)만 허용합니다.")
        return parts.hostname, port

    async def _wait_turn(self, origin: str, delay: float):
        last = self._last.get(origin)
        if last is not None:
            wait = last + delay - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
        self._last[origin] = time.monotonic()

    async def _raw_get(self, url: str, *, delay: float) -> httpx.Response:
        """검사·간격을 지키며 GET. 리다이렉트도 한 단계씩 다시 검사한다. 본문은 최대 MAX_BYTES."""
        for _ in range(MAX_REDIRECTS + 1):
            host, port = self._check_url(url)
            await _check_public(host, port)
            origin = f"{urlsplit(url).scheme}://{host}"
            await self._wait_turn(origin, delay)
            try:
                async with self._client.stream("GET", url) as res:
                    if res.status_code in (301, 302, 303, 307, 308) and res.headers.get("location"):
                        url = clean_url(urljoin(url, res.headers["location"]))
                        continue
                    body = bytearray()
                    async for chunk in res.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise FetchError("페이지가 너무 큽니다 (2MB 초과).")
                    # 본문은 이미 압축이 풀려 있으므로 압축·길이 헤더를 빼고 다시 만든다 (글자 인코딩 판별은 httpx 에 맡김)
                    headers = [(k, v) for k, v in res.headers.items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")]
                    return httpx.Response(res.status_code, headers=headers, content=bytes(body), request=res.request)
            except httpx.HTTPError as exc:
                raise FetchError(f"읽기 실패: {exc.__class__.__name__}") from exc
        raise FetchError("리다이렉트가 너무 많습니다.")

    async def _robots_for(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.hostname}"
        if origin in self._robots:
            return self._robots[origin]
        parser = RobotFileParser()
        try:
            res = await self._raw_get(origin + "/robots.txt", delay=MIN_DELAY_SEC)
            if res.status_code >= 500:
                parser = None  # 서버 오류면 보수적으로 읽지 않는다
            elif res.status_code >= 400:
                parser.parse([])  # robots.txt 없음 = 제한 없음
            else:
                parser.parse(res.text.splitlines())
        except FetchError as exc:
            if "공인 인터넷" in str(exc) or "주소를 찾을 수 없" in str(exc):
                raise  # 주소 자체가 거부된 경우는 그 이유를 그대로 알린다
            parser = None
        self._robots[origin] = parser
        return parser

    async def fetch(self, url: str) -> Page:
        url = clean_url(url)
        self._check_url(url)
        robots = await self._robots_for(url)
        if robots is None:
            raise FetchError("robots.txt 를 확인할 수 없어 건너뜁니다.")
        if not robots.can_fetch(USER_AGENT, url):
            raise FetchError("robots.txt 가 허용하지 않는 페이지입니다.")
        delay = min(MAX_DELAY_SEC, max(MIN_DELAY_SEC, float(robots.crawl_delay(USER_AGENT) or 0)))
        res = await self._raw_get(url, delay=delay)
        if res.status_code != 200:
            raise FetchError(f"HTTP {res.status_code}")
        ctype = res.headers.get("content-type", "").lower()
        if not (ctype.startswith("text/html") or ctype.startswith("text/plain") or ctype.startswith("application/xhtml")):
            raise FetchError(f"텍스트 페이지가 아닙니다: {ctype or '알 수 없음'}")
        final_url = str(res.request.url) if res.request else url
        text = decode_body(res.content, ctype)
        if ctype.startswith("text/plain"):
            return Page(url=final_url, title="", text=text, lang=None)
        return html_to_page(final_url, text)
