from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any


TOURNAMENT_LINK_PATTERN = re.compile(
    r"/regions/(?P<region_id>\d+)/tournaments/(?P<tournament_id>\d+)/(?P<slug>[^\s\"'<>]+)",
    re.IGNORECASE,
)
VERIFIED_TOURNAMENT_PATTERN = re.compile(
    r"/Regions/(?P<region_id>\d+)/Tournaments/(?P<tournament_id>\d+)/Seasons/(?P<season_id>\d+)"
    r"(?:/Stages/(?P<stage_id>\d+))?/Show/(?P<slug>[^\s\"'<>]+)",
    re.IGNORECASE,
)


def extract_tournament_catalog(html: str, verified_match_id: str | None = None) -> list[dict[str, Any]]:
    verified = _extract_verified_tournament(html, verified_match_id)
    verified_key = None
    if verified:
        verified_key = (verified["region_id"], verified["tournament_id"])

    records: dict[tuple[str, str], dict[str, Any]] = {}

    for match in TOURNAMENT_LINK_PATTERN.finditer(html):
        region_id = match.group("region_id")
        tournament_id = match.group("tournament_id")
        slug = match.group("slug").strip().rstrip("/")
        key = (region_id, tournament_id)
        record = {
            "region_id": region_id,
            "tournament_id": tournament_id,
            "slug": slug,
            "display_name": _slug_to_name(slug),
            "source": "navigation_link",
            "scrape_status": "discovered_navigation_link",
            "verified_match_id": "",
            "season_id": "",
            "stage_id": "",
        }
        if key == verified_key and verified is not None:
            record.update(verified)
        records[key] = record

    if verified and verified_key not in records:
        records[verified_key] = verified

    return sorted(records.values(), key=lambda row: (int(row["region_id"]), int(row["tournament_id"])))


def export_tournament_catalog_csv(
    html_path: str | Path,
    output_path: str | Path,
    verified_match_id: str | None = None,
) -> int:
    html_file = Path(html_path)
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    records = extract_tournament_catalog(html_file.read_text(encoding="utf-8", errors="ignore"), verified_match_id)
    if not records:
        return 0

    with output_file.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)

    return len(records)


def extract_verified_tournament(html: str, verified_match_id: str | None = None) -> dict[str, Any] | None:
    return _extract_verified_tournament(html, verified_match_id)


def _extract_verified_tournament(html: str, verified_match_id: str | None) -> dict[str, Any] | None:
    match = VERIFIED_TOURNAMENT_PATTERN.search(html)
    if not match:
        return None

    slug = match.group("slug").strip().rstrip("/")
    return {
        "region_id": match.group("region_id"),
        "tournament_id": match.group("tournament_id"),
        "slug": slug,
        "display_name": _slug_to_name(slug),
        "source": "verified_match_page",
        "scrape_status": "verified_match_events",
        "verified_match_id": verified_match_id or "",
        "season_id": match.group("season_id") or "",
        "stage_id": match.group("stage_id") or "",
    }


def _slug_to_name(slug: str) -> str:
    words = slug.replace("/", "").split("-")
    return " ".join(word.capitalize() for word in words if word)
