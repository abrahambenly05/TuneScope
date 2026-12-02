import asyncio

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.history import ListeningHistory
from app.services.deezer import get_artist_top_tracks, get_related_artists, get_track


def get_seed_track_ids(db: Session, user_id: int, limit: int = 3) -> list[int]:
    rows = (
        db.query(ListeningHistory.external_id)
        .filter(ListeningHistory.user_id == user_id)
        .group_by(ListeningHistory.external_id)
        .order_by(func.count(ListeningHistory.id).desc())
        .limit(limit)
        .all()
    )
    return [row.external_id for row in rows]


def get_played_track_ids(db: Session, user_id: int) -> set[int]:
    rows = (
        db.query(ListeningHistory.external_id)
        .filter(ListeningHistory.user_id == user_id)
        .distinct()
        .all()
    )
    return {row.external_id for row in rows}


async def build_recommendations(
    db: Session, user_id: int, limit: int = 20
) -> list[dict]:
    seed_track_ids = get_seed_track_ids(db, user_id)
    if not seed_track_ids:
        return []

    seed_tracks = await asyncio.gather(
        *(get_track(track_id) for track_id in seed_track_ids),
        return_exceptions=True,
    )

    known_artist_ids: set[int] = set()
    seed_artist_ids: list[int] = []
    for track in seed_tracks:
        if isinstance(track, BaseException):
            continue

        artist_id = track.get("artist", {}).get("id")
        if artist_id is None or artist_id in known_artist_ids:
            continue

        known_artist_ids.add(artist_id)
        seed_artist_ids.append(artist_id)

    if not seed_artist_ids:
        return []

    related_groups = await asyncio.gather(
        *(get_related_artists(artist_id) for artist_id in seed_artist_ids),
        return_exceptions=True,
    )

    related_artist_ids: list[int] = []
    for related in related_groups:
        if isinstance(related, BaseException):
            continue

        for artist in related:
            related_id = artist.get("id")
            if related_id is None or related_id in known_artist_ids:
                continue

            known_artist_ids.add(related_id)
            related_artist_ids.append(related_id)

    if not related_artist_ids:
        return []

    track_groups = await asyncio.gather(
        *(
            get_artist_top_tracks(artist_id, limit=3)
            for artist_id in related_artist_ids
        ),
        return_exceptions=True,
    )

    seen_track_ids = get_played_track_ids(db, user_id)
    recommendations: list[dict] = []
    for top_tracks in track_groups:
        if len(recommendations) >= limit:
            break
        if isinstance(top_tracks, BaseException):
            continue

        for track in top_tracks:
            track_id = track.get("id")
            if track_id is None or track_id in seen_track_ids:
                continue

            seen_track_ids.add(track_id)
            recommendations.append(track)
            if len(recommendations) >= limit:
                break

    return recommendations