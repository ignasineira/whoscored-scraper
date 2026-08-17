from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import requests


JSON_SCRIPT_PATTERNS = [
    r"window\.__INITIAL_STATE__\s*=\s*({.*?});",
    r"var\s+MatchCentre\s*=\s*({.*?});",
    r"var\s+matchCentreData\s*=\s*({.*?});",
    r"window\.matchcentreData\s*=\s*({.*?});",
    r"window\['matchCentreData'\]\s*=\s*({.*?});",
]

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Upgrade-Insecure-Requests": "1",
}


class WhoScoredScraper:
    """Esqueleto inicial para descargar y parsear páginas de WhoScored."""

    def __init__(self, base_url: str = "https://es.whoscored.com") -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def fetch_page(self, url: str, output_path: Path | None = None) -> str:
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        html = response.text
        if self._is_blocked_html(html):
            raise RuntimeError("WhoScored devolvió una página de bloqueo/Cloudflare para esa URL.")

        if output_path is not None:
            output_path.write_text(html, encoding="utf-8")

        return html

    def fetch_json(self, url: str) -> dict[str, Any]:
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return response.json()

    def parse_match_page(self, html: str) -> dict[str, Any]:
        title = self._extract_title(html)
        match_id = self._find_match_id(html)
        return {"title": title, "match_id": match_id, "events": []}

    def extract_events(self, html: str) -> list[dict[str, Any]]:
        """Intenta extraer eventos JSON embebidos en la página de partido."""
        json_data = self._extract_embedded_json(html)
        if not json_data:
            return []

        events = self._find_events_in_json(json_data)
        return [e for e in events if isinstance(e, dict)]

    def fetch_match_events(self, match_url: str, output_path: Path | None = None) -> list[dict[str, Any]]:
        html = self.fetch_page(match_url, output_path=output_path)
        match_id = self.extract_match_id_from_url(match_url) or self._find_match_id(html)
        raw_events = self.extract_events(html)
        return [self.parse_event(raw_event, match_id, match_url) for raw_event in raw_events]

    def parse_event(self, raw_event: dict[str, Any], match_id: str | None = None, match_url: str | None = None) -> dict[str, Any]:
        qualifiers = self._extract_qualifiers(raw_event)
        return {
            "id": str(raw_event.get("id") or raw_event.get("eventId") or raw_event.get("eventIndex") or ""),
            "match_id": match_id,
            "match_url": match_url,
            "event_index": raw_event.get("index") or raw_event.get("eventIndex") or raw_event.get("eventId"),
            "minute": raw_event.get("minute"),
            "second": raw_event.get("second"),
            "period": self._normalize_value(raw_event.get("period")),
            "team_id": raw_event.get("teamId") or raw_event.get("team_id"),
            "player_id": raw_event.get("playerId") or raw_event.get("player_id"),
            "related_player_id": raw_event.get("relatedPlayerId") or raw_event.get("related_player_id"),
            "action_type": self._normalize_value(raw_event.get("type") or raw_event.get("action")),
            "outcome": self._normalize_value(raw_event.get("outcomeType") or raw_event.get("outcome")),
            "x": raw_event.get("x"),
            "y": raw_event.get("y"),
            "end_x": raw_event.get("endX") or raw_event.get("end_x") or qualifiers.get("PassEndX") or qualifiers.get("BlockedX"),
            "end_y": raw_event.get("endY") or raw_event.get("end_y") or qualifiers.get("PassEndY") or qualifiers.get("BlockedY"),
            "body_part": self._infer_body_part(raw_event, qualifiers),
            "possession": raw_event.get("possession"),
            "possession_team_id": raw_event.get("possessionTeamId") or raw_event.get("possession_team_id"),
            "context": {
                "qualifiers": qualifiers,
                "satisfied_events_types": raw_event.get("satisfiedEventsTypes"),
                "is_touch": raw_event.get("isTouch"),
                "is_shot": raw_event.get("isShot"),
                "is_goal": raw_event.get("isGoal"),
                "related_event_id": raw_event.get("relatedEventId"),
                "blocked_x": raw_event.get("blockedX"),
                "blocked_y": raw_event.get("blockedY"),
                "goal_mouth_y": raw_event.get("goalMouthY"),
                "goal_mouth_z": raw_event.get("goalMouthZ"),
            },
            "raw": raw_event,
        }

    def _extract_embedded_json(self, html: str) -> dict[str, Any] | None:
        for pattern in JSON_SCRIPT_PATTERNS:
            match = re.search(pattern, html, re.DOTALL)
            if not match:
                continue
            json_text = match.group(1)
            try:
                return json.loads(json_text)
            except json.JSONDecodeError:
                cleaned = self._clean_json_text(json_text)
                try:
                    return json.loads(cleaned)
                except json.JSONDecodeError:
                    continue
        match_centre_data = self._extract_match_centre_data(html)
        if match_centre_data is not None:
            return match_centre_data
        return None

    def _extract_match_centre_data(self, html: str) -> dict[str, Any] | None:
        for pattern in (r"matchCentreData\s*:\s*{", r'"matchCentreData"\s*:\s*{'):
            match = re.search(pattern, html)
            if not match:
                continue
            brace_index = html.find("{", match.start())
            if brace_index == -1:
                continue
            json_text = self._extract_balanced_braces(html, brace_index)
            if not json_text:
                continue
            try:
                return json.loads(json_text)
            except json.JSONDecodeError:
                cleaned = self._clean_json_text(json_text)
                try:
                    return json.loads(cleaned)
                except json.JSONDecodeError:
                    continue
        return None

    def _clean_json_text(self, text: str) -> str:
        text = re.sub(r"//.*?$", "", text, flags=re.MULTILINE)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
        text = re.sub(r",\s*([}\]])", r"\1", text)
        return text.strip()

    def _extract_balanced_braces(self, text: str, start_index: int) -> str | None:
        if start_index < 0 or start_index >= len(text) or text[start_index] != "{":
            return None

        depth = 0
        in_string = False
        escape = False
        quote_char = ""

        for index in range(start_index, len(text)):
            char = text[index]

            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == quote_char:
                    in_string = False
                continue

            if char in ('"', "'"):
                in_string = True
                quote_char = char
                continue

            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start_index:index + 1]

        return None

    def _normalize_value(self, value: Any) -> Any:
        if isinstance(value, dict):
            for key in ("displayName", "name", "value"):
                if key in value:
                    return value[key]
        return value

    def _find_events_in_json(self, data: Any) -> list[dict[str, Any]]:
        if isinstance(data, dict):
            if "events" in data and isinstance(data["events"], list):
                return data["events"]
            for value in data.values():
                events = self._find_events_in_json(value)
                if events:
                    return events
        elif isinstance(data, list):
            for item in data:
                events = self._find_events_in_json(item)
                if events:
                    return events
        return []

    def _find_match_id(self, html: str) -> str | None:
        match = re.search(r"matchId\s*[:=]\s*['\"]?(\d+)['\"]?", html)
        if match:
            return match.group(1)
        match = re.search(r"/matches?/(\d+)", html, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    def extract_match_id_from_url(self, url: str) -> str | None:
        match = re.search(r"/matches?/(\d+)", url, re.IGNORECASE)
        if match:
            return match.group(1)
        match = re.search(r"/(\d+)(?:/|$)", url)
        if match:
            return match.group(1)
        return None

    def _extract_title(self, html: str) -> str:
        match = re.search(r"<title>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
        if not match:
            return ""
        return re.sub(r"\s+", " ", match.group(1)).strip()

    def _is_blocked_html(self, html: str) -> bool:
        blocked_signals = [
            "Attention Required! | Cloudflare",
            "Sorry, you have been blocked",
            "enable cookies",
        ]
        return any(signal in html for signal in blocked_signals)

    def _extract_qualifiers(self, raw_event: dict[str, Any]) -> dict[str, Any]:
        qualifiers: dict[str, Any] = {}
        for qualifier in raw_event.get("qualifiers", []) or []:
            qualifier_type = qualifier.get("type", {})
            name = qualifier_type.get("displayName") or qualifier_type.get("name")
            if not name:
                continue
            value = qualifier.get("value")
            if value is None:
                qualifiers[name] = True
                continue
            try:
                qualifiers[name] = float(value)
            except (TypeError, ValueError):
                qualifiers[name] = value
        return qualifiers

    def _infer_body_part(self, raw_event: dict[str, Any], qualifiers: dict[str, Any]) -> Any:
        explicit = self._normalize_value(raw_event.get("bodyPart") or raw_event.get("body_part"))
        if explicit:
            return explicit
        for body_part in ("RightFoot", "LeftFoot", "Head", "OtherBodyPart", "Hands"):
            if body_part in qualifiers:
                return body_part
        return None
