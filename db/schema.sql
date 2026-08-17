PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS leagues (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT
);

CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    short_name TEXT,
    league_id TEXT,
    FOREIGN KEY (league_id) REFERENCES leagues(id)
);

CREATE TABLE IF NOT EXISTS players (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    team_id TEXT,
    position TEXT,
    FOREIGN KEY (team_id) REFERENCES teams(id)
);

CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    competition_id TEXT,
    home_team_id TEXT,
    away_team_id TEXT,
    kickoff_at TEXT,
    venue TEXT,
    status TEXT,
    score_home INTEGER,
    score_away INTEGER,
    url TEXT,
    FOREIGN KEY (competition_id) REFERENCES leagues(id),
    FOREIGN KEY (home_team_id) REFERENCES teams(id),
    FOREIGN KEY (away_team_id) REFERENCES teams(id)
);

CREATE TABLE IF NOT EXISTS match_events (
    id TEXT PRIMARY KEY,
    match_id TEXT NOT NULL,
    event_index INTEGER NOT NULL,
    minute INTEGER,
    second INTEGER,
    period TEXT,
    team_id TEXT,
    player_id TEXT,
    related_player_id TEXT,
    action_type TEXT,
    outcome TEXT,
    x REAL,
    y REAL,
    end_x REAL,
    end_y REAL,
    body_part TEXT,
    possession INTEGER,
    possession_team_id TEXT,
    context_json TEXT,
    raw_json TEXT,
    FOREIGN KEY (match_id) REFERENCES matches(id),
    FOREIGN KEY (team_id) REFERENCES teams(id),
    FOREIGN KEY (player_id) REFERENCES players(id),
    FOREIGN KEY (related_player_id) REFERENCES players(id)
);

CREATE TABLE IF NOT EXISTS event_players (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    role TEXT NOT NULL,
    FOREIGN KEY (event_id) REFERENCES match_events(id),
    FOREIGN KEY (player_id) REFERENCES players(id)
);

CREATE TABLE IF NOT EXISTS tournament_catalog (
    tournament_id TEXT PRIMARY KEY,
    region_id TEXT,
    slug TEXT NOT NULL,
    display_name TEXT NOT NULL,
    source TEXT,
    scrape_status TEXT NOT NULL,
    verified_match_id TEXT,
    season_id TEXT,
    stage_id TEXT,
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS match_catalog (
    match_id TEXT PRIMARY KEY,
    tournament_id TEXT,
    season_id TEXT,
    stage_id TEXT,
    match_url TEXT,
    home_team_id TEXT,
    away_team_id TEXT,
    home_team_name TEXT,
    away_team_name TEXT,
    kickoff_at TEXT,
    competition_name TEXT,
    venue_name TEXT,
    score TEXT,
    match_status TEXT,
    discovery_source TEXT,
    scrape_status TEXT NOT NULL,
    quality_status TEXT NOT NULL,
    events_count INTEGER NOT NULL DEFAULT 0,
    html_path TEXT,
    last_scraped_at TEXT,
    last_checked_at TEXT,
    notes TEXT,
    FOREIGN KEY (tournament_id) REFERENCES tournament_catalog(tournament_id)
);

CREATE TABLE IF NOT EXISTS quality_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id TEXT NOT NULL,
    check_name TEXT NOT NULL,
    check_status TEXT NOT NULL,
    details_json TEXT,
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (match_id) REFERENCES match_catalog(match_id)
);

CREATE TABLE IF NOT EXISTS scrape_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_type TEXT NOT NULL,
    status TEXT NOT NULL,
    source_path TEXT,
    source_url TEXT,
    details_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_match_events_match_event_index
    ON match_events(match_id, event_index);

CREATE INDEX IF NOT EXISTS idx_match_events_team
    ON match_events(team_id);

CREATE INDEX IF NOT EXISTS idx_match_events_player
    ON match_events(player_id);

CREATE INDEX IF NOT EXISTS idx_tournament_catalog_status
    ON tournament_catalog(scrape_status);

CREATE INDEX IF NOT EXISTS idx_match_catalog_tournament
    ON match_catalog(tournament_id, season_id, stage_id);

CREATE INDEX IF NOT EXISTS idx_match_catalog_scrape_status
    ON match_catalog(scrape_status);

CREATE INDEX IF NOT EXISTS idx_match_catalog_quality_status
    ON match_catalog(quality_status);

CREATE INDEX IF NOT EXISTS idx_quality_checks_match
    ON quality_checks(match_id, checked_at);

CREATE INDEX IF NOT EXISTS idx_scrape_runs_type
    ON scrape_runs(run_type, created_at);
