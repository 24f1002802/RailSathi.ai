"""SQLite-backed service for live crowd-sourced train coach comfort reports."""

import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional
from uuid import uuid4

from app.config import Settings, get_settings
from app.models.train import (
    CoachPulseCoachSummary,
    CoachPulseReportRequest,
    CoachPulseResponse,
)


class CoachPulseService:
    """Stores and aggregates real-time passenger comfort reports (crowd, AC, water) per train & coach."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.db_path = self.settings.DATABASE_PATH
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS coach_pulse_reports (
                    id TEXT PRIMARY KEY,
                    train_number TEXT NOT NULL,
                    coach TEXT NOT NULL,
                    crowd_level TEXT NOT NULL,
                    ac_status TEXT NOT NULL,
                    water_status TEXT NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_coach_pulse_train_time ON coach_pulse_reports (train_number, created_at DESC)"
            )
            conn.commit()

    def submit_report(self, train_number: str, payload: CoachPulseReportRequest) -> CoachPulseResponse:
        """Record a passenger coach comfort report and return the updated train summary."""
        coach = payload.coach.strip().upper()[:12]
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO coach_pulse_reports (id, train_number, coach, crowd_level, ac_status, water_status, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid4().hex,
                    train_number.strip(),
                    coach,
                    payload.crowd_level,
                    payload.ac_status,
                    payload.water_status,
                    (payload.note or "").strip() or None,
                    now_iso,
                ),
            )
            conn.commit()
        return self.get_pulse(train_number)

    def get_pulse(self, train_number: str, window_hours: int = 12) -> CoachPulseResponse:
        """Return aggregated comfort summaries per coach from recent reports."""
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=window_hours)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT coach, crowd_level, ac_status, water_status, note, created_at
                FROM coach_pulse_reports
                WHERE train_number = ? AND created_at >= ?
                ORDER BY created_at DESC
                LIMIT 100
                """,
                (train_number.strip(), cutoff_iso),
            ).fetchall()

        grouped: Dict[str, List[sqlite3.Row]] = {}
        for r in rows:
            grouped.setdefault(r["coach"], []).append(r)

        coaches: List[CoachPulseCoachSummary] = []
        for coach_code, items in grouped.items():
            crowd_counts = Counter(i["crowd_level"] for i in items)
            dominant_crowd = crowd_counts.most_common(1)[0][0]
            ac_status = items[0]["ac_status"]
            water_status = items[0]["water_status"]
            coaches.append(
                CoachPulseCoachSummary(
                    coach=coach_code,
                    reports_count=len(items),
                    dominant_crowd=dominant_crowd,
                    ac_status=ac_status,
                    water_status=water_status,
                    last_reported_at=items[0]["created_at"],
                )
            )

        coaches.sort(key=lambda c: c.last_reported_at, reverse=True)
        recent = [
            {
                "coach": r["coach"],
                "crowd_level": r["crowd_level"],
                "ac_status": r["ac_status"],
                "water_status": r["water_status"],
                "note": r["note"],
                "created_at": r["created_at"],
            }
            for r in rows[:10]
        ]

        return CoachPulseResponse(
            train_number=train_number.strip(),
            total_reports=len(rows),
            coaches=coaches,
            recent_reports=recent,
        )


_coach_pulse_services: Dict[str, CoachPulseService] = {}


def get_coach_pulse_service(settings: Optional[Settings] = None) -> CoachPulseService:
    """Return cached CoachPulseService keyed by DATABASE_PATH."""
    cfg = settings or get_settings()
    svc = _coach_pulse_services.get(cfg.DATABASE_PATH)
    if svc is None:
        svc = CoachPulseService(settings=cfg)
        _coach_pulse_services[cfg.DATABASE_PATH] = svc
    return svc
