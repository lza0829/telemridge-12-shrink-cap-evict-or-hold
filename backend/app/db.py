from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS devices(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL UNIQUE,
          online TEXT NOT NULL DEFAULT '是',
          last_seen TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS policy(
          id INTEGER PRIMARY KEY CHECK(id=1),
          buffer_cap INTEGER NOT NULL,
          soft_water INTEGER NOT NULL,
          hard_water INTEGER NOT NULL,
          backpressure TEXT NOT NULL,
          downsample_n INTEGER NOT NULL,
          replay_window_sec INTEGER NOT NULL,
          frozen TEXT NOT NULL DEFAULT '否',
          shrink_mode TEXT NOT NULL DEFAULT '钉住现深'
        );
        CREATE TABLE IF NOT EXISTS buffer_rows(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER NOT NULL,
          seq INTEGER NOT NULL,
          payload TEXT NOT NULL,
          status TEXT NOT NULL,
          drop_kind TEXT,
          at TEXT NOT NULL,
          UNIQUE(device_id, seq)
        );
        CREATE TABLE IF NOT EXISTS disconnects(
          device_id INTEGER PRIMARY KEY,
          since TEXT,
          pending INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS acks(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER NOT NULL,
          seq INTEGER NOT NULL,
          cloud_ref TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS half_ingest(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          status TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          device_id INTEGER,
          kind TEXT NOT NULL,
          detail TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS verify_proj(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          kind TEXT NOT NULL,
          projection TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS shrink_records(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          at TEXT NOT NULL,
          mode TEXT NOT NULL,
          action TEXT NOT NULL,
          old_cap INTEGER NOT NULL,
          new_cap INTEGER NOT NULL,
          pre_depth INTEGER NOT NULL,
          post_depth INTEGER NOT NULL,
          dropped_count INTEGER NOT NULL DEFAULT 0,
          dropped_json TEXT NOT NULL DEFAULT '[]',
          detail TEXT NOT NULL DEFAULT ''
        );
        """
    )
    # 轻量迁移：旧库补列（新库的 CREATE 已含这些列，此处幂等）
    policy_cols = {r["name"] for r in conn.execute("PRAGMA table_info(policy)").fetchall()}
    if "shrink_mode" not in policy_cols:
        conn.execute(
            "ALTER TABLE policy ADD COLUMN shrink_mode TEXT NOT NULL DEFAULT '钉住现深'"
        )
    row_cols = {r["name"] for r in conn.execute("PRAGMA table_info(buffer_rows)").fetchall()}
    if "drop_kind" not in row_cols:
        conn.execute("ALTER TABLE buffer_rows ADD COLUMN drop_kind TEXT")
