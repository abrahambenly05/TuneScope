import asyncio

import httpx

from app.services.deezer import search_tracks
from app.services.lastfm import get_tag_top_tracks

MOODS: dict[str, str] = {
    "chill": "chill",
    "focus": "ambient",
    "workout": "workout",
    "happy": "happy",
    "sad": "sad",
    "party": "party",
}

MAX_TRACKS_PER_ARTIST = 2


async def discover_tracks_by_mood(mood: str, limit: int = 12) -> list[dict]:
    tag = MOODS.get(mood)
    if tag is None:
        return []

    try:
        tagged_tracks = await get_tag_top_tracks(tag, limit=limit * 3)
    except httpx.HTTPError:
        return []

    queries: list[str] = []
    artist_counts: dict[str, int] = {}
    for item in tagged_tracks:
        title = item.get("name")
        artist = item.get("artist", {}).get("name")
        if not title or not artist:
            continue

        if artist_counts.get(artist, 0) >= MAX_TRACKS_PER_ARTIST:
            continue

        artist_counts[artist] = artist_counts.get(artist, 0) + 1
        queries.append(f"{artist} {title}")

    results = await asyncio.gather(
        *(search_tracks(query, limit=1) for query in queries),
        return_exceptions=True,
    )

    tracks: list[dict] = []
    seen_ids: set[int] = set()
    for result in results:
        if len(tracks) >= limit:
            break
        if isinstance(result, BaseException) or not result:
            continue

        track = result[0]
        track_id = track.get("id")
        if track_id is None or track_id in seen_ids:
            continue

        seen_ids.add(track_id)
        tracks.append(track)

    return tracks