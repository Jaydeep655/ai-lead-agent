"""Read a business's own homepage safely and turn it into yes/no signals. No AI is involved here."""
import http.client
import ipaddress
import re
import socket
import ssl
import time
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .sources import CATEGORIES, UA, Lead

MAX_BYTES, TIMEOUT, DEADLINE = 700_000, 6, 12
ROLE_EMAIL = re.compile(r"^(info|contact|hello|enquiries|enquiry|inquiry|office|reception|admin|sales|support|"
                        r"bookings?|appointments?|reservations?|mail|care|service)@", re.I)
EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", re.I)
BOOKING = re.compile(
    r"book (?:now|online|an? |your )|online booking|make (?:a|an) (?:booking|reservation|appointment)|"
    r"(?:request|schedule) (?:a|an|your) (?:appointment|visit|table)|reserve (?:a|your) table|order online|"
    r"calendly\.com|fresha\.com|booksy\.com|treatwell|opentable|resy\.com|dentally|practo\.com|setmore|"
    r"simplybook|mindbody|acuityscheduling|zomato\.com/.*/order|/book(?:ing|-online|-now)?[/\"'?]|"
    # a link whose own address names a booking page, but not files such as stylesheets
    r"href=[\"'][^\"'>]*(?:appointment|reservation|order-now|order-online|booking)[^\"'>.]*(?:\.html?|\.php)?[\"'?#]", re.I)
SPAM = re.compile(r"casino|gamstop|sports ?betting|slot machine|online slots", re.I)
COPYRIGHT = re.compile(r"(?:©|&copy;|copyright)\D{0,30}((?:19|20)\d\d)(?:\s*[-–]\s*((?:19|20)\d\d))?", re.I)


class Blocked(Exception):
    pass


def public_ip(host: str, port: int) -> str:
    """Resolve a host and refuse anything that is not on the public internet (map data is user-edited)."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = [i[4][0] for i in infos]
    if not ips or any(not ipaddress.ip_address(ip.split("%")[0]).is_global for ip in ips):
        raise Blocked("address is not public")
    return next((ip for ip in ips if ":" not in ip), ips[0])


def _request(url: str, deadline: float):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise Blocked("unsupported address")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in (80, 443):
        raise Blocked("unsupported port")
    # connect to the exact IP that was checked, so DNS cannot change in between
    sock = socket.create_connection((public_ip(parts.hostname, port), port), timeout=TIMEOUT)
    try:
        if parts.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
        conn = http.client.HTTPConnection(parts.hostname, port, timeout=TIMEOUT)
        conn.sock = sock
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        conn.request("GET", path, headers={**UA, "Accept": "text/html,*/*;q=0.5", "Accept-Encoding": "identity"})
        res = conn.getresponse()
        body = b""
        while len(body) < MAX_BYTES and time.monotonic() < deadline:
            chunk = res.read1(65536)
            if not chunk:
                break
            body += chunk
        return res.status, res.headers, body
    finally:
        sock.close()


def fetch(url: str) -> tuple[int, str, str]:
    """GET with up to 4 redirects, each one checked again. Returns (status, final url, text)."""
    deadline = time.monotonic() + DEADLINE
    for _ in range(5):
        status, headers, body = _request(url, deadline)
        if status in (301, 302, 303, 307, 308) and headers.get("Location"):
            url = urljoin(url, headers["Location"])
            continue
        return status, url, body.decode(headers.get_content_charset() or "utf-8", "replace")
    raise Blocked("too many redirects")


def allowed(url: str) -> bool:
    parts = urlsplit(url)
    try:
        status, _, text = fetch(f"{parts.scheme}://{parts.netloc}/robots.txt")
    except Exception:
        return True  # no readable robots.txt; the page request itself will show if the site is down
    if status != 200 or "<html" in text[:500].lower():
        return True
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA["User-Agent"], url)


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.viewport, self.description, self.title = [], False, False, ""
        self._skip, self._title = 0, False

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag == "title":
            self._title = True
        elif tag == "meta":
            name = a.get("name", "").lower()
            self.viewport |= name == "viewport"
            self.description |= name == "description" and len(a.get("content", "").strip()) > 20

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._title = False

    def handle_data(self, data):
        if self._title:
            self.title += data
        elif not self._skip and data.strip():
            self.text.append(data.strip())


def _theirs(page_text: str, name: str, category: str) -> bool:
    """Old domains get resold. Check the page is still about this business before judging it."""
    if len(SPAM.findall(page_text)) >= 3:
        return False
    kind = re.compile(CATEGORIES[category][4], re.I)
    words = [w for w in re.findall(r"[^\W\d_]{4,}", name.lower()) if not kind.search(w)]
    return bool(kind.search(page_text)) or any(w in page_text.lower() for w in words)


def read_signals(html: str, final_url: str, category: str, today: date | None = None, name: str = "") -> tuple[str, dict, str]:
    """Return (site status, signals with their evidence, a general business email or '')."""
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)  # commented-out code is not on the page
    page = _Page()
    page.feed(html)
    text = " ".join(page.text)
    emails = [e for e in EMAIL.findall(html) if ROLE_EMAIL.match(e)]
    email = emails[0].lower() if emails else ""
    signals = {}
    if urlsplit(final_url).scheme == "http":
        signals["not secure"] = "The site opens without HTTPS, so browsers mark it as not secure."
    if not page.viewport:
        signals["not mobile ready"] = "The homepage has no mobile viewport setting."
    if len(text) < 200:  # built in the browser by JavaScript: the words on it cannot be judged from here
        return "script only", signals, email
    if name and not _theirs(f"{page.title} {text}", name, category):
        return "not theirs", {}, ""
    if CATEGORIES[category][3] and not BOOKING.search(html):
        signals["no online booking"] = "No booking, appointment or ordering link was found on the homepage."
    if not page.description:
        signals["weak search setup"] = "The homepage has no meta description for search results."
    years = [int(y) for m in COPYRIGHT.findall(text) for y in m if y]
    this_year = (today or date.today()).year
    if years and max(years) <= this_year - 3:
        signals["looks outdated"] = f"The copyright notice on the homepage still says {max(years)}."
    return "ok", signals, email


def inspect(lead: Lead) -> Lead:
    lead.signals = {}
    if not lead.website:
        lead.site_status = "not listed"
        lead.signals["no website listed"] = "No website is listed for this business on OpenStreetMap."
        return lead
    host = (urlsplit(lead.website).hostname or "").removeprefix("www.")
    if re.search(r"(^|\.)(facebook|instagram|linkedin|wa|linktr)\.(com|me|ee)$", host):
        lead.site_status = "social page only"
        lead.signals["social page only"] = f"The listed website is a {host} page, not its own site."
        return lead
    try:
        if not allowed(lead.website):
            lead.site_status = "disallowed"
            return lead
        status, final, html = fetch(lead.website)
        if status >= 400:
            lead.site_status = "unreachable"
            return lead
        lead.site_status, lead.signals, email = read_signals(html, final, lead.category, name=lead.name)
        lead.email = lead.email or email
    except socket.gaierror as e:
        lead.site_status = "unreachable"
        if e.errno == socket.EAI_NONAME:  # the name does not exist, as opposed to a temporary failure
            lead.site_status = "down"
            lead.signals = {"website down": "The web address listed for this business no longer exists."}
    except Exception:
        lead.site_status = "unreachable"
    return lead


def inspect_all(leads: list[Lead]) -> list[Lead]:
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(inspect, leads))
