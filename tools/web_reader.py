
import ipaddress
import re
import socket
import urllib.parse
import urllib.request
from html.parser import HTMLParser


MAX_PAGE_SIZE = 1_500_000
MAX_TEXT_LENGTH = 15_000
TIMEOUT = 15


def validate_url(url):
    parsed = urllib.parse.urlsplit(url.strip())

    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS webpages are supported.")

    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid webpage URL.")

    hostname = parsed.hostname.lower()

    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise ValueError("Local addresses are not allowed.")

    try:
        addresses = {
            ipaddress.ip_address(hostname)
        }
    except ValueError:
        try:
            addresses = {
                ipaddress.ip_address(item[4][0])
                for item in socket.getaddrinfo(
                    hostname, None, type=socket.SOCK_STREAM
                )
            }
        except OSError as error:
            raise ValueError("Could not resolve webpage address.") from error

    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private or local network addresses are not allowed.")

    return parsed


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(
            req, fp, code, msg, headers, newurl
        )


class WebpageParser(HTMLParser):
    IGNORED_TAGS = {
        "script", "style", "noscript", "svg",
        "nav", "footer", "header", "iframe",
        "form", "button"
    }

    def __init__(self):
        super().__init__()
        self.title = []
        self.text = []
        self.ignored_depth = 0
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORED_TAGS:
            self.ignored_depth += 1
            return

        if tag == "title":
            self.in_title = True

        if tag in {"p", "div", "br", "h1", "h2", "h3", "li"}:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORED_TAGS and self.ignored_depth:
            self.ignored_depth -= 1

        if tag == "title":
            self.in_title = False

        if tag in {"p", "div", "br", "h1", "h2", "h3", "li"}:
            self.text.append("\n")

    def handle_data(self, data):
        if self.ignored_depth:
            return

        cleaned = data.strip()

        if not cleaned:
            return

        if self.in_title:
            self.title.append(cleaned)
        else:
            self.text.append(cleaned)


def read_webpage(url):
    url = url.strip()
    validate_url(url)

    opener = urllib.request.build_opener(SafeRedirectHandler())

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "KenBot/1.0",
            "Accept": "text/html",
        },
    )

    with opener.open(request, timeout=TIMEOUT) as response:
        content_type = response.headers.get_content_type()

        if content_type != "text/html":
            raise ValueError("This URL does not return an HTML webpage.")

        content = response.read(MAX_PAGE_SIZE + 1)

        if len(content) > MAX_PAGE_SIZE:
            raise ValueError("Webpage is too large to process.")

        final_url = response.geturl()
        validate_url(final_url)

        charset = response.headers.get_content_charset() or "utf-8"

    html = content.decode(charset, errors="replace")

    parser = WebpageParser()
    parser.feed(html)

    title = " ".join(parser.title).strip()
    text = re.sub(r"\s+", " ", " ".join(parser.text)).strip()

    if not text:
        raise ValueError("No readable webpage text was found.")

    return {
        "title": title or "Untitled webpage",
        "url": final_url,
        "content": text[:MAX_TEXT_LENGTH],
    }
