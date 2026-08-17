from __future__ import annotations

import csv
import html as html_lib
import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

from src.catalog import extract_tournament_catalog, extract_verified_tournament
from src.db import EventStore
from src.scraper import WhoScoredScraper


BASE_URL = "https://www.whoscored.com"
MATCH_LINK_PATTERN = re.compile(r"/matches/\d+/live/[^\"'#<>\s]+", re.IGNORECASE)
STAGE_LINK_PATTERN = re.compile(
    r"/regions/\d+/tournaments/\d+/seasons/\d+/stages/\d+/(?:show|fixtures)/[^\"'#<>\s]+",
    re.IGNORECASE,
)
OPTION_PATTERN_TEMPLATE = r'<select id="{select_id}"[^>]*>(?P<body>.*?)</select>'
OPTION_VALUE_PATTERN = re.compile(r'value="(?P<value>[^"]+)"', re.IGNORECASE)
TOURNAMENT_FIXTURES_PATTERN = re.compile(
    r'<script type="application/json" data-hypernova-key="tournamentfixtures"[^>]*><!--(?P<payload>.*?)--></script>',
    re.IGNORECASE | re.DOTALL,
)


def sync_tournaments_from_csv(store: EventStore, csv_path: str | Path) -> int:
    with Path(csv_path).open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return store.upsert_tournament_catalog(rows)


def sync_tournaments_from_html(
    store: EventStore,
    html_path: str | Path,
    verified_match_id: str | None = None,
) -> int:
    html = Path(html_path).read_text(encoding="utf-8", errors="ignore")
    records = extract_tournament_catalog(html, verified_match_id=verified_match_id)
    return store.upsert_tournament_catalog(records)


def register_match_from_html(
    store: EventStore,
    html_path: str | Path,
    match_url: str,
) -> dict[str, Any]:
    html_file = Path(html_path)
    html = html_file.read_text(encoding="utf-8", errors="ignore")

    scraper = WhoScoredScraper()
    data = scraper._extract_embedded_json(html) or {}
    events = [scraper.parse_event(event, scraper.extract_match_id_from_url(match_url), match_url) for event in scraper.extract_events(html)]
    verified_tournament = extract_verified_tournament(html, verified_match_id=scraper.extract_match_id_from_url(match_url))

    match_record = build_match_catalog_record(
        scraper=scraper,
        html=html,
        match_url=match_url,
        html_path=html_file,
        match_data=data,
        events=events,
        verified_tournament=verified_tournament,
    )
    quality_checks = build_quality_checks(match_record, events)

    if verified_tournament:
        store.upsert_tournament_catalog([verified_tournament])

    _sync_match_entities(store, match_record, data, match_url)
    store.insert_events(events)
    store.upsert_match_catalog(match_record)
    store.replace_quality_checks(match_record["match_id"], quality_checks)
    store.record_scrape_run(
        run_type="register_match_html",
        status="success",
        source_path=str(html_file),
        source_url=match_url,
        details={
            "match_id": match_record["match_id"],
            "events_count": match_record["events_count"],
            "quality_status": match_record["quality_status"],
        },
    )
    return {"match_record": match_record, "quality_checks": quality_checks}


def discover_stage_urls(scraper: WhoScoredScraper, seed_url: str) -> list[str]:
    html = scraper.fetch_page(seed_url)
    stage_urls = _extract_select_urls(html, "stages")
    if stage_urls:
        return stage_urls
    stage_urls = extract_stage_urls(html)
    if stage_urls:
        return stage_urls
    return [seed_url]


def discover_match_urls_from_stage_urls(
    scraper: WhoScoredScraper,
    stage_urls: list[str],
    delay_seconds: float = 1.0,
    progress_label: str | None = None,
) -> list[str]:
    discovered: list[str] = []
    seen: set[str] = set()
    seen_match_keys: set[str] = set()

    for index, stage_url in enumerate(stage_urls, start=1):
        page_candidates = _build_stage_page_candidates(stage_url)
        stage_discovered_before = len(discovered)
        for page_label, page_url in page_candidates:
            if progress_label:
                _emit_progress(
                    f"[{progress_label}] descubriendo etapa {index}/{len(stage_urls)} "
                    f"fuente={page_label}"
                )
            try:
                html = scraper.fetch_page(page_url)
            except Exception as exc:
                if progress_label:
                    _emit_progress(
                        f"[{progress_label}] etapa {index}/{len(stage_urls)} "
                        f"fuente={page_label} falló: {exc}"
                    )
                continue

            candidate_urls = extract_match_urls(html)
            candidate_urls.extend(extract_match_urls_from_tournamentfixtures(html))
            for match_url in candidate_urls:
                match_key = scraper.extract_match_id_from_url(match_url) or match_url
                if match_key in seen_match_keys or match_url in seen:
                    continue
                seen_match_keys.add(match_key)
                seen.add(match_url)
                discovered.append(match_url)

        if progress_label:
            added = len(discovered) - stage_discovered_before
            _emit_progress(
                f"[{progress_label}] etapa {index}/{len(stage_urls)} "
                f"agregó={added} acumulado={len(discovered)} partidos"
            )
        if index < len(stage_urls) and delay_seconds > 0:
            time.sleep(delay_seconds)

    return discovered


def scrape_match_batch(
    store: EventStore,
    match_urls: list[str],
    output_dir: str | Path,
    delay_min: float = 3.0,
    delay_max: float = 7.0,
    max_matches: int | None = None,
    skip_existing: bool = True,
    progress_label: str | None = None,
) -> dict[str, Any]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    scraper = WhoScoredScraper()
    existing_match_ids = store.existing_match_ids() if skip_existing else set()

    queued_urls: list[str] = []
    skipped_existing = 0
    for url in match_urls:
        match_id = scraper.extract_match_id_from_url(url)
        if skip_existing and match_id and match_id in existing_match_ids:
            skipped_existing += 1
            continue
        queued_urls.append(url)

    if max_matches is not None:
        queued_urls = queued_urls[:max_matches]

    results = {
        "discovered_urls": len(match_urls),
        "queued_urls": len(queued_urls),
        "skipped_existing": skipped_existing,
        "scraped_success": 0,
        "scraped_empty": 0,
        "scraped_failed": 0,
        "match_ids": [],
        "failed_urls": [],
    }

    consecutive_failures = 0
    for index, match_url in enumerate(queued_urls, start=1):
        match_id = scraper.extract_match_id_from_url(match_url) or f"batch_{index+1}"
        html_path = output_path / f"{match_id}.html"
        if progress_label:
            _emit_progress(f"[{progress_label}] partido {index}/{len(queued_urls)} match_id={match_id}")

        try:
            html = scraper.fetch_page(match_url, output_path=html_path)
            result = _register_match_html_payload(
                store=store,
                scraper=scraper,
                html=html,
                html_path=html_path,
                match_url=match_url,
                run_type="scrape_match_batch",
            )

            results["match_ids"].append(result["match_record"]["match_id"])
            if result["match_record"]["events_count"] > 0:
                results["scraped_success"] += 1
            else:
                results["scraped_empty"] += 1
            if progress_label:
                _emit_progress(
                    f"[{progress_label}] match_id={result['match_record']['match_id']} "
                    f"eventos={result['match_record']['events_count']} "
                    f"quality={result['match_record']['quality_status']}"
                )
            consecutive_failures = 0
        except Exception as exc:
            consecutive_failures += 1
            results["scraped_failed"] += 1
            results["failed_urls"].append({"match_url": match_url, "error": str(exc)})
            store.record_scrape_run(
                run_type="scrape_match_batch",
                status="failed",
                source_path=str(html_path) if html_path.exists() else None,
                source_url=match_url,
                details={"error": str(exc), "match_id": match_id},
            )
            cooldown = min(90.0, max(delay_max * 4, 20.0) * consecutive_failures)
            if progress_label:
                _emit_progress(f"[{progress_label}] match_id={match_id} falló: {exc}. cooldown={cooldown:.1f}s")
            time.sleep(cooldown)
            continue

        if index < len(queued_urls):
            time.sleep(random.uniform(delay_min, delay_max))

    return results


def scrape_seed_plan(
    store: EventStore,
    plan_path: str | Path,
    limit_total: int | None = None,
    seed_name: str | None = None,
    skip_existing: bool = True,
) -> dict[str, Any]:
    plan_file = Path(plan_path)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    seeds = plan.get("seeds", [])
    if seed_name:
        seeds = [seed for seed in seeds if seed.get("name") == seed_name]

    global_delay_min = float(plan.get("delay_min", 3.0))
    global_delay_max = float(plan.get("delay_max", 5.0))
    global_discovery_delay = float(plan.get("discovery_delay", 0.8))

    results: dict[str, Any] = {
        "plan_path": str(plan_file),
        "seed_name": seed_name,
        "seeds_total": len(seeds),
        "seeds_processed": 0,
        "scraped_success": 0,
        "scraped_empty": 0,
        "scraped_failed": 0,
        "skipped_existing": 0,
        "discovered_urls": 0,
        "queued_urls": 0,
        "per_seed": [],
    }

    remaining = limit_total
    discovery_scraper = WhoScoredScraper()

    for seed in seeds:
        if not seed.get("enabled", True):
            continue
        if remaining is not None and remaining <= 0:
            break

        seed_label = seed.get("name") or seed["seed_url"]
        _emit_progress(f"[plan] seed={seed_label} iniciando")
        seed_limit = int(seed.get("limit", 50))
        if remaining is not None:
            seed_limit = min(seed_limit, remaining)

        try:
            stage_urls = discover_stage_urls(discovery_scraper, seed["seed_url"])
            _emit_progress(f"[plan] seed={seed_label} etapas={len(stage_urls)}")
            match_urls = discover_match_urls_from_stage_urls(
                discovery_scraper,
                stage_urls,
                delay_seconds=float(seed.get("discovery_delay", global_discovery_delay)),
                progress_label=seed_label,
            )
            _emit_progress(f"[plan] seed={seed_label} partidos_descubiertos={len(match_urls)}")
        except Exception as exc:
            seed_result = {
                "name": seed.get("name"),
                "seed_url": seed["seed_url"],
                "stage_urls": [],
                "discovered_urls": 0,
                "queued_urls": 0,
                "skipped_existing": 0,
                "scraped_success": 0,
                "scraped_empty": 0,
                "scraped_failed": 1,
                "match_ids": [],
                "failed_urls": [{"match_url": seed["seed_url"], "error": str(exc)}],
            }
            results["per_seed"].append(seed_result)
            results["seeds_processed"] += 1
            results["scraped_failed"] += 1
            _emit_progress(f"[plan] seed={seed_label} abortado durante discovery: {exc}")
            continue

        batch_result = scrape_match_batch(
            store=store,
            match_urls=match_urls,
            output_dir=seed["output_dir"],
            delay_min=float(seed.get("delay_min", global_delay_min)),
            delay_max=float(seed.get("delay_max", global_delay_max)),
            max_matches=seed_limit,
            skip_existing=skip_existing,
            progress_label=seed_label,
        )

        seed_result = {
            "name": seed.get("name"),
            "seed_url": seed["seed_url"],
            "stage_urls": stage_urls,
            **batch_result,
        }
        results["per_seed"].append(seed_result)
        results["seeds_processed"] += 1
        results["scraped_success"] += batch_result["scraped_success"]
        results["scraped_empty"] += batch_result["scraped_empty"]
        results["scraped_failed"] += batch_result["scraped_failed"]
        results["skipped_existing"] += batch_result["skipped_existing"]
        results["discovered_urls"] += batch_result["discovered_urls"]
        results["queued_urls"] += batch_result["queued_urls"]
        _emit_progress(
            f"[plan] seed={seed_label} completo success={batch_result['scraped_success']} "
            f"empty={batch_result['scraped_empty']} failed={batch_result['scraped_failed']} "
            f"skip={batch_result['skipped_existing']}"
        )

        if remaining is not None:
            remaining -= batch_result["scraped_success"] + batch_result["scraped_empty"]

        cooldown_seconds = float(seed.get("cooldown_after_seed", 10.0))
        if cooldown_seconds > 0 and (remaining is None or remaining > 0):
            time.sleep(cooldown_seconds)

    results["remaining_after_run"] = remaining
    return results


def build_match_catalog_record(
    scraper: WhoScoredScraper,
    html: str,
    match_url: str,
    html_path: Path,
    match_data: dict[str, Any],
    events: list[dict[str, Any]],
    verified_tournament: dict[str, Any] | None,
) -> dict[str, Any]:
    match_id = scraper.extract_match_id_from_url(match_url) or scraper._find_match_id(html)
    home = match_data.get("home", {})
    away = match_data.get("away", {})

    quality_checks = build_quality_checks(
        {
            "match_id": match_id,
            "home_team_id": home.get("teamId"),
            "away_team_id": away.get("teamId"),
        },
        events,
    )
    quality_status = summarize_quality(quality_checks)

    return {
        "match_id": match_id,
        "tournament_id": verified_tournament.get("tournament_id") if verified_tournament else None,
        "season_id": verified_tournament.get("season_id") if verified_tournament else None,
        "stage_id": verified_tournament.get("stage_id") if verified_tournament else None,
        "match_url": match_url,
        "home_team_id": str(home.get("teamId")) if home.get("teamId") is not None else None,
        "away_team_id": str(away.get("teamId")) if away.get("teamId") is not None else None,
        "home_team_name": home.get("name"),
        "away_team_name": away.get("name"),
        "kickoff_at": match_data.get("startTime") or match_data.get("startDate"),
        "competition_name": verified_tournament.get("display_name") if verified_tournament else None,
        "venue_name": match_data.get("venueName"),
        "score": match_data.get("ftScore") or match_data.get("score"),
        "match_status": match_data.get("elapsed"),
        "discovery_source": "saved_match_html",
        "scrape_status": "parsed_events" if events else "fetched_html",
        "quality_status": quality_status,
        "events_count": len(events),
        "html_path": str(html_path),
        "last_scraped_at": None,
        "notes": None,
    }


def _emit_progress(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def build_quality_checks(match_record: dict[str, Any], events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    minutes = [event.get("minute") for event in events if isinstance(event.get("minute"), int)]
    distinct_team_ids = {str(event.get("team_id")) for event in events if event.get("team_id") is not None}
    player_ids = {str(event.get("player_id")) for event in events if event.get("player_id") is not None}

    checks = [
        {
            "check_name": "has_match_id",
            "check_status": "pass" if match_record.get("match_id") else "fail",
            "details": {"match_id": match_record.get("match_id")},
        },
        {
            "check_name": "has_events",
            "check_status": "pass" if events else "fail",
            "details": {"events_count": len(events)},
        },
        {
            "check_name": "has_two_teams",
            "check_status": "pass" if len(distinct_team_ids) >= 2 else "warn",
            "details": {"team_ids": sorted(distinct_team_ids)},
        },
        {
            "check_name": "has_player_ids",
            "check_status": "pass" if player_ids else "warn",
            "details": {"players_with_id": len(player_ids)},
        },
        {
            "check_name": "minute_range_reasonable",
            "check_status": "pass" if minutes and max(minutes) >= 45 else "warn",
            "details": {
                "min_minute": min(minutes) if minutes else None,
                "max_minute": max(minutes) if minutes else None,
            },
        },
    ]
    return checks


def summarize_quality(checks: list[dict[str, Any]]) -> str:
    statuses = {check["check_status"] for check in checks}
    if "fail" in statuses:
        has_events = next((check for check in checks if check["check_name"] == "has_events"), None)
        if has_events and has_events["check_status"] == "fail":
            return "empty"
        return "partial"
    if "warn" in statuses:
        return "partial"
    return "ok"


def _sync_match_entities(
    store: EventStore,
    match_record: dict[str, Any],
    match_data: dict[str, Any],
    match_url: str,
) -> None:
    home = match_data.get("home", {})
    away = match_data.get("away", {})

    tournament_id = match_record.get("tournament_id")
    if tournament_id:
        store.insert_league({"id": tournament_id, "name": match_record.get("competition_name") or f"Tournament {tournament_id}"})

    store.upsert_team(
        {
            "id": match_record.get("home_team_id"),
            "name": match_record.get("home_team_name"),
            "league_id": tournament_id,
        }
    )
    store.upsert_team(
        {
            "id": match_record.get("away_team_id"),
            "name": match_record.get("away_team_name"),
            "league_id": tournament_id,
        }
    )

    for side, team_id in ((home, match_record.get("home_team_id")), (away, match_record.get("away_team_id"))):
        for player in side.get("players", []):
            store.upsert_player(
                {
                    "id": str(player.get("playerId")) if player.get("playerId") is not None else None,
                    "name": player.get("name"),
                    "team_id": team_id,
                    "position": player.get("position"),
                }
            )

    home_scores = home.get("scores", {})
    away_scores = away.get("scores", {})
    store.upsert_match(
        {
            "id": match_record.get("match_id"),
            "competition_id": tournament_id,
            "home_team_id": match_record.get("home_team_id"),
            "away_team_id": match_record.get("away_team_id"),
            "kickoff_at": match_record.get("kickoff_at"),
            "venue": match_record.get("venue_name"),
            "status": match_record.get("match_status"),
            "score_home": home_scores.get("fulltime"),
            "score_away": away_scores.get("fulltime"),
            "url": match_url,
        }
    )


def extract_match_urls(html: str, base_url: str = BASE_URL) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for raw_link in MATCH_LINK_PATTERN.findall(html):
        clean_link = raw_link.split("?")[0]
        normalized = _to_absolute_url(clean_link, base_url=base_url)
        if normalized in seen:
            continue
        seen.add(normalized)
        urls.append(normalized)
    return urls


def extract_stage_urls(html: str, base_url: str = BASE_URL) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for raw_link in STAGE_LINK_PATTERN.findall(html):
        clean_link = raw_link.split("?")[0]
        normalized = _to_absolute_url(clean_link, base_url=base_url)
        normalized = _swap_stage_view(normalized, source_view="fixtures", target_view="show")
        if normalized in seen:
            continue
        seen.add(normalized)
        urls.append(normalized)
    return urls


def extract_match_urls_from_tournamentfixtures(html: str, base_url: str = BASE_URL) -> list[str]:
    match = TOURNAMENT_FIXTURES_PATTERN.search(html)
    if not match:
        return []

    try:
        payload = json.loads(match.group("payload"))
    except json.JSONDecodeError:
        return []

    tournaments = payload.get("tournaments")
    if not isinstance(tournaments, list):
        return []

    urls: list[str] = []
    seen: set[str] = set()
    for tournament in tournaments:
        if not isinstance(tournament, dict):
            continue
        matches = tournament.get("matches")
        if not isinstance(matches, list):
            continue
        for match_record in matches:
            if not isinstance(match_record, dict):
                continue
            match_id = match_record.get("id")
            if match_id in (None, ""):
                continue
            match_url = _to_absolute_url(f"/matches/{match_id}/live", base_url=base_url)
            if match_url in seen:
                continue
            seen.add(match_url)
            urls.append(match_url)
    return urls


def _extract_select_urls(html: str, select_id: str, base_url: str = BASE_URL) -> list[str]:
    select_pattern = re.compile(
        OPTION_PATTERN_TEMPLATE.format(select_id=re.escape(select_id)),
        re.IGNORECASE | re.DOTALL,
    )
    match = select_pattern.search(html)
    if not match:
        return []

    urls: list[str] = []
    seen: set[str] = set()
    for option in OPTION_VALUE_PATTERN.finditer(match.group("body")):
        value = html_lib.unescape(option.group("value"))
        normalized = _to_absolute_url(value, base_url=base_url)
        if normalized in seen:
            continue
        seen.add(normalized)
        urls.append(normalized)
    return urls


def _to_absolute_url(value: str, base_url: str = BASE_URL) -> str:
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if not value.startswith("/"):
        value = f"/{value}"
    return f"{base_url}{value}"


def _build_stage_page_candidates(stage_url: str) -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    seen: set[str] = set()
    for label, url in (
        ("stage", _swap_stage_view(stage_url, source_view="fixtures", target_view="show")),
        ("fixtures", _swap_stage_view(stage_url, source_view="show", target_view="fixtures")),
    ):
        if url in seen:
            continue
        seen.add(url)
        candidates.append((label, url))
    return candidates


def _swap_stage_view(stage_url: str, source_view: str, target_view: str) -> str:
    pattern = f"/{source_view}/"
    replacement = f"/{target_view}/"
    if pattern not in stage_url:
        return stage_url
    return stage_url.replace(pattern, replacement, 1)


def _register_match_html_payload(
    store: EventStore,
    scraper: WhoScoredScraper,
    html: str,
    html_path: Path,
    match_url: str,
    run_type: str,
) -> dict[str, Any]:
    data = scraper._extract_embedded_json(html) or {}
    match_id = scraper.extract_match_id_from_url(match_url)
    events = [scraper.parse_event(event, match_id, match_url) for event in scraper.extract_events(html)]
    verified_tournament = extract_verified_tournament(html, verified_match_id=match_id)

    match_record = build_match_catalog_record(
        scraper=scraper,
        html=html,
        match_url=match_url,
        html_path=html_path,
        match_data=data,
        events=events,
        verified_tournament=verified_tournament,
    )
    quality_checks = build_quality_checks(match_record, events)

    if verified_tournament:
        store.upsert_tournament_catalog([verified_tournament])

    _sync_match_entities(store, match_record, data, match_url)
    store.insert_events(events)
    store.upsert_match_catalog(match_record)
    store.replace_quality_checks(match_record["match_id"], quality_checks)
    store.record_scrape_run(
        run_type=run_type,
        status="success" if events else "empty",
        source_path=str(html_path),
        source_url=match_url,
        details={
            "match_id": match_record["match_id"],
            "events_count": match_record["events_count"],
            "quality_status": match_record["quality_status"],
        },
    )
    return {"match_record": match_record, "quality_checks": quality_checks}
