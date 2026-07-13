from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db
from app.schemas.episodes import IngestRssRequest, IngestRssResponse
from app.services.rss_ingest import ingest_rss_feed

router = APIRouter(tags=["ingestion"])


@router.post("/ingest/rss", response_model=IngestRssResponse)
def ingest_rss(
    payload: IngestRssRequest,
    db: Session = Depends(get_db),
) -> IngestRssResponse:
    settings = get_settings()
    feed_url = payload.rss_feed_url or settings.rss_feed_url

    try:
        result = ingest_rss_feed(db=db, feed_url=feed_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return IngestRssResponse(
        job=result.job,
        summary=result.summary,
        episodes=result.episodes,
    )
