"""Conservative subset of Podcasting 2.0 liveItem, license and contentLink."""

import re
import xml.etree.ElementTree as ET
from datetime import datetime

from . import publisher

NS = "{https://podcastindex.org/namespace/1.0}"
AUTHOR = "{http://www.itunes.com/dtds/podcast-1.0.dtd}author"
LICENSES = {
    "cc-by-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "cc0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}
RSS = re.compile(
    r"(?:^|\s)https://([a-z0-9.-]{3,253})(/(?:[a-z0-9_./~-]{1,500}\.(?:rss|xml)|(?:[a-z0-9_./~-]{1,500}/)?(?:feed|rss)/?))(?=\s|$)",
    re.ASCII | re.IGNORECASE,
)


class NoDTD(ET.TreeBuilder):
    def doctype(self, *args):
        raise ValueError("External definitions not allowed")


def timestamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt.timestamp()


def grant(data, host, row, now):
    """Require an explicit rights statement and an exact live link back to the platform."""
    try:
        root = ET.fromstring(data.decode("utf-8"), parser=ET.XMLParser(target=NoDTD()))
    except ET.ParseError as error:
        raise ValueError("Malformed RSS") from error
    channels = root.findall("channel")
    if root.tag != "rss" or len(channels) != 1:
        raise ValueError("Expected one RSS channel")
    channel = channels[0]
    if (channel.findtext("language") or "").strip().lower().split("-")[0] != "en":
        raise ValueError("Unsupported language")
    matches = [
        item
        for item in channel.findall(NS + "liveItem")
        if item.get("status") == "live"
        and any(link.get("href") == row.url for link in item.findall(NS + "contentLink"))
    ]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous simulcast")
    item = matches[0]
    start = timestamp(item.get("start", ""))
    end = timestamp(item.get("end", "")) if "end" in item.attrib else now + 180
    if abs(start - timestamp(row.started_at)) > 300 or start > now or end <= now:
        raise ValueError("Different broadcast window")
    notices = channel.findall(NS + "license") + item.findall(NS + "license")
    licenses = {(node.text or "").strip().lower() for node in notices}
    if len(licenses) != 1 or not licenses.issubset(LICENSES):
        raise ValueError("Explicit compatible license required")
    license_id = licenses.pop()
    if any(
        len(node) or node.get("url", LICENSES[license_id]) != LICENSES[license_id] for node in notices
    ):
        raise ValueError("Ambiguous license terms")
    enclosures = item.findall("enclosure")
    if len(enclosures) != 1 or enclosures[0].get("type") != "audio/mpeg":
        raise ValueError("Expected one MP3")
    url = enclosures[0].get("url", "")
    base = publisher.origin(host)
    if not url.startswith(base + "/"):
        raise ValueError("Audio outside the publisher origin")
    path = publisher.validate_path(url[len(base) :])
    author = item.findtext(AUTHOR) or channel.findtext(AUTHOR) or channel.findtext("title")
    title = item.findtext("title")
    guid = item.findtext("guid") or item.get("start")
    notice = item.findtext("copyright") or channel.findtext("copyright") or ""
    if (
        not author
        or not title
        or not guid
        or len(author) + len(title) + len(notice) > 768
        or len(guid) > 512
    ):
        raise ValueError("Missing or invalid attribution")
    return (
        path,
        min(end, now + 180),
        guid,
        {
            "credit": " · ".join(filter(None, (author, title, notice))),
            "license": license_id.upper(),
            "license_url": LICENSES[license_id],
            "audio_source": url,
        },
    )
