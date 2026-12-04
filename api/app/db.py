"""SQLite アクセス層。

個人用プロトタイプのため、標準ライブラリ sqlite3 のみで実装している。
PostGIS へ移行する場合はこのモジュールを差し替える（docker-compose.yml と
README の「PostGIS への移行」参照）。環境変数 SHONAN_DB_PATH で DB の場所を変更でき、
テストでは一時ファイルを指定する。
"""
import os
import sqlite3
from pathlib import Path

from .data import SPOTS

SCHEMA = """
CREATE TABLE IF NOT EXISTS spots (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quests (
    id INTEGER PRIMARY KEY,
    spot_id INTEGER NOT NULL REFERENCES spots(id),
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    reward_xp INTEGER NOT NULL,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY,
    spot_id INTEGER NOT NULL REFERENCES spots(id),
    checked_at TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    gps_accuracy_m REAL
);
CREATE TABLE IF NOT EXISTS progress (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    xp INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);
"""


def db_path() -> Path:
    default = Path(__file__).resolve().parent.parent / "shonan_rpg.db"
    return Path(os.environ.get("SHONAN_DB_PATH", default))


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM spots").fetchone()[0]
        if count == 0:
            for spot in SPOTS:
                cur = conn.execute(
                    "INSERT INTO spots (name, lat, lng, category, description) VALUES (?, ?, ?, ?, ?)",
                    (spot["name"], spot["lat"], spot["lng"], spot["category"], spot["description"]),
                )
                conn.execute(
                    "INSERT INTO quests (spot_id, title, description, reward_xp) VALUES (?, ?, ?, ?)",
                    (cur.lastrowid, spot["quest_title"], spot["quest_description"], spot["reward_xp"]),
                )
        conn.execute("INSERT OR IGNORE INTO progress (id, xp) VALUES (1, 0)")
