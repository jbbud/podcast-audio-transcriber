from dataclasses import dataclass

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Episode, Job
from app.services.rss_parser import parse_rss


@dataclass(frozen=True)
class IngestSummary:
    feed_url: str
    parsed: int
    created: int
    updated: int
    skipped: int


@dataclass(frozen=True)
class IngestResult:
    job: Job
    summary: IngestSummary
    episodes: list[Episode]


def fetch_feed(feed_url: str) -> bytes:
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        response = client.get(feed_url)
        response.raise_for_status()
        return response.content


def ingest_rss_feed(db: Session, feed_url: str) -> IngestResult:
    if not feed_url.strip():
        raise ValueError("RSS feed URL is required")

    job = Job(job_type="ingest_rss", status="running", progress=0.0)
    db.add(job)
    db.commit()
    db.refresh(job)

    created = 0
    updated = 0
    skipped = 0
    touched: list[Episode] = []

    try:
        excluded_guids = get_settings().excluded_rss_guid_set
        xml_text = fetch_feed(feed_url)
        parsed_episodes = parse_rss(xml_text)
        total = len(parsed_episodes) or 1

        for index, parsed in enumerate(parsed_episodes, start=1):
            if parsed.rss_guid and parsed.rss_guid in excluded_guids:
                skipped += 1
                job.progress = round(index / total, 4)
                continue

            if not parsed.enclosure_url:
                skipped += 1
                continue

            episode = _find_existing_episode(
                db,
                rss_guid=parsed.rss_guid,
                enclosure_url=parsed.enclosure_url,
            )

            if episode is None:
                episode = Episode(
                    rss_feed_url=feed_url,
                    rss_guid=parsed.rss_guid,
                    title=parsed.title,
                    description=parsed.description,
                    published_at=parsed.published_at,
                    episode_url=parsed.episode_url,
                    enclosure_url=parsed.enclosure_url,
                    enclosure_type=parsed.enclosure_type,
                    enclosure_length=parsed.enclosure_length,
                    status="discovered",
                    split="unset",
                )
                db.add(episode)
                created += 1
            else:
                episode.rss_feed_url = feed_url
                episode.rss_guid = parsed.rss_guid or episode.rss_guid
                episode.title = parsed.title
                episode.description = parsed.description
                episode.published_at = parsed.published_at
                episode.episode_url = parsed.episode_url
                episode.enclosure_url = parsed.enclosure_url
                episode.enclosure_type = parsed.enclosure_type
                episode.enclosure_length = parsed.enclosure_length
                updated += 1

            touched.append(episode)
            job.progress = round(index / total, 4)

        job.status = "succeeded"
        job.progress = 1.0
        db.add(job)
        db.commit()

        for episode in touched:
            db.refresh(episode)
        db.refresh(job)

    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        db.add(job)
        db.commit()
        db.refresh(job)
        raise

    return IngestResult(
        job=job,
        summary=IngestSummary(
            feed_url=feed_url,
            parsed=len(parsed_episodes),
            created=created,
            updated=updated,
            skipped=skipped,
        ),
        episodes=touched,
    )


def _find_existing_episode(
    db: Session,
    rss_guid: str | None,
    enclosure_url: str,
) -> Episode | None:
    conditions = [Episode.enclosure_url == enclosure_url]
    if rss_guid:
        conditions.append(Episode.rss_guid == rss_guid)

    statement = select(Episode).where(or_(*conditions)).limit(1)
    return db.scalars(statement).first()
