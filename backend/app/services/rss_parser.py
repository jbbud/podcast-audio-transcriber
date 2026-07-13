from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from xml.etree import ElementTree


@dataclass(frozen=True)
class ParsedEpisode:
    rss_guid: str | None
    title: str
    description: str | None
    published_at: datetime | None
    episode_url: str | None
    enclosure_url: str
    enclosure_type: str | None
    enclosure_length: int | None


def parse_rss(xml_text: str | bytes) -> list[ParsedEpisode]:
    feedparser_items = _parse_with_feedparser(xml_text)
    if feedparser_items is not None:
        return feedparser_items
    return _parse_with_elementtree(xml_text)


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _parse_with_feedparser(xml_text: str | bytes) -> list[ParsedEpisode] | None:
    try:
        import feedparser  # type: ignore[import-not-found]
    except ImportError:
        return None

    parsed_feed = feedparser.parse(xml_text)
    if getattr(parsed_feed, "bozo", False) and not parsed_feed.entries:
        return None

    episodes: list[ParsedEpisode] = []
    for entry in parsed_feed.entries:
        enclosure = _first_feedparser_enclosure(entry)
        enclosure_url = (
            (enclosure.get("href") or enclosure.get("url")) if enclosure else None
        )
        if not enclosure_url:
            continue

        episodes.append(
            ParsedEpisode(
                rss_guid=_clean_text(entry.get("id") or entry.get("guid")),
                title=_clean_text(entry.get("title")) or "Untitled episode",
                description=_clean_text(
                    entry.get("summary") or entry.get("description")
                ),
                published_at=_feedparser_datetime(entry),
                episode_url=_clean_text(entry.get("link")),
                enclosure_url=enclosure_url,
                enclosure_type=_clean_text(enclosure.get("type")) if enclosure else None,
                enclosure_length=_safe_int(enclosure.get("length")) if enclosure else None,
            )
        )
    return episodes


def _first_feedparser_enclosure(entry: Any) -> dict[str, Any] | None:
    enclosures = entry.get("enclosures") or []
    if enclosures:
        return dict(enclosures[0])

    links = entry.get("links") or []
    for link in links:
        if link.get("rel") == "enclosure":
            return dict(link)
    return None


def _feedparser_datetime(entry: Any) -> datetime | None:
    parsed_time = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed_time:
        return parse_datetime(entry.get("published") or entry.get("updated"))
    return datetime(*parsed_time[:6], tzinfo=timezone.utc)


def _parse_with_elementtree(xml_text: str | bytes) -> list[ParsedEpisode]:
    root = ElementTree.fromstring(xml_text)
    channel = root.find("channel")
    if channel is None:
        channel = root.find(".//channel")
    if channel is None:
        raise ValueError("RSS channel not found")

    episodes: list[ParsedEpisode] = []
    for item in channel.findall("item"):
        enclosure = item.find("enclosure")
        enclosure_url = enclosure.attrib.get("url") if enclosure is not None else None
        if not enclosure_url:
            continue

        episodes.append(
            ParsedEpisode(
                rss_guid=_find_text(item, "guid"),
                title=_find_text(item, "title") or "Untitled episode",
                description=_find_text(item, "description"),
                published_at=parse_datetime(_find_text(item, "pubDate")),
                episode_url=_find_text(item, "link"),
                enclosure_url=enclosure_url,
                enclosure_type=enclosure.attrib.get("type") if enclosure is not None else None,
                enclosure_length=_safe_int(enclosure.attrib.get("length"))
                if enclosure is not None
                else None,
            )
        )
    return episodes


def _find_text(item: ElementTree.Element, tag_name: str) -> str | None:
    element = item.find(tag_name)
    if element is None or element.text is None:
        return None
    return _clean_text(element.text)


def _safe_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
