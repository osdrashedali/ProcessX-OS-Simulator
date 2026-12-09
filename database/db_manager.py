"""SQLite persistence for ProcessX (processes, history, settings, samples, demo users, ACL)."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.process_model import Process

DEFAULT_SETTINGS = {"theme": "dark", "speed": "5", "default_memory_kb": "1024", "quantum": "2"}


def app_data_dir() -> str:
    base = os.environ.get("APPDATA") if sys.platform.startswith("win") else os.path.expanduser("~/.local/share")
    path = os.path.join(base or os.path.expanduser("~"), "ProcessX")
    os.makedirs(path, exist_ok=True)
    return path


class DatabaseManager:
    def __init__(self, path: Optional[str] = None):
        self.path = path or os.path.join(app_data_dir(), "processx.db")
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create()

    def _create(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS processes (
            pid TEXT PRIMARY KEY, name TEXT NOT NULL, arrival INTEGER NOT NULL, burst INTEGER NOT NULL,
            priority INTEGER NOT NULL DEFAULT 0, deadline INTEGER, period INTEGER,
            memory INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'New');
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, module TEXT NOT NULL,
            algorithm TEXT NOT NULL, config TEXT NOT NULL, summary TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sample_configs (
            name TEXT PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS demo_users (
            username TEXT PRIMARY KEY, pw_hash TEXT NOT NULL, role TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS permissions (
            resource TEXT NOT NULL, username TEXT NOT NULL, perms TEXT NOT NULL,
            PRIMARY KEY (resource, username));
        """)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ---- processes ----------------------------------------------------------
    def save_process(self, p: Process) -> None:
        """Insert or update (no duplicate records for the same PID)."""
        self.conn.execute(
            "INSERT INTO processes(pid,name,arrival,burst,priority,deadline,period,memory,status) "
            "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(pid) DO UPDATE SET name=excluded.name, "
            "arrival=excluded.arrival, burst=excluded.burst, priority=excluded.priority, "
            "deadline=excluded.deadline, period=excluded.period, memory=excluded.memory, status=excluded.status",
            (p.pid, p.name, p.arrival, p.burst, p.priority, p.deadline, p.period, p.memory, p.status))
        self.conn.commit()

    def replace_processes(self, procs: List[Process]) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM processes")
            for p in procs:
                self.conn.execute(
                    "INSERT INTO processes VALUES(?,?,?,?,?,?,?,?,?)",
                    (p.pid, p.name, p.arrival, p.burst, p.priority, p.deadline, p.period, p.memory, p.status))

    def delete_process(self, pid: str) -> None:
        self.conn.execute("DELETE FROM processes WHERE pid=?", (pid,))
        self.conn.commit()

    def load_processes(self) -> List[Process]:
        rows = self.conn.execute("SELECT * FROM processes ORDER BY rowid").fetchall()
        return [Process.from_dict(dict(r)) for r in rows]

    # ---- history ------------------------------------------------------------
    def add_history(self, module: str, algorithm: str, config: Any, summary: Any) -> int:
        cur = self.conn.execute(
            "INSERT INTO history(created,module,algorithm,config,summary) VALUES(?,?,?,?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), module, algorithm,
             json.dumps(config, default=str), json.dumps(summary, default=str)))
        self.conn.commit()
        return cur.lastrowid

    def history(self, limit: int = 200, module: Optional[str] = None) -> List[dict]:
        q, args = "SELECT * FROM history", []
        if module:
            q += " WHERE module=?"; args.append(module)
        q += " ORDER BY id DESC LIMIT ?"; args.append(limit)
        out = []
        for r in self.conn.execute(q, args).fetchall():
            d = dict(r)
            d["config"], d["summary"] = json.loads(d["config"]), json.loads(d["summary"])
            out.append(d)
        return out

    def clear_history(self) -> None:
        self.conn.execute("DELETE FROM history"); self.conn.commit()

    # ---- settings -----------------------------------------------------------
    def get_setting(self, key: str) -> str:
        r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else DEFAULT_SETTINGS.get(key, "")

    def set_setting(self, key: str, value: Any) -> None:
        self.conn.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, str(value)))
        self.conn.commit()

    # ---- sample configurations ---------------------------------------------
    def save_sample(self, name: str, kind: str, data: Any) -> None:
        self.conn.execute("INSERT INTO sample_configs VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET "
                          "kind=excluded.kind, data=excluded.data", (name, kind, json.dumps(data)))
        self.conn.commit()

    def samples(self, kind: Optional[str] = None) -> Dict[str, Any]:
        q = "SELECT * FROM sample_configs" + (" WHERE kind=?" if kind else "")
        rows = self.conn.execute(q, [kind] if kind else []).fetchall()
        return {r["name"]: json.loads(r["data"]) for r in rows}

    # ---- demo users & permissions ------------------------------------------
    def save_user(self, username: str, pw_hash: str, role: str) -> None:
        self.conn.execute("INSERT INTO demo_users VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET "
                          "pw_hash=excluded.pw_hash, role=excluded.role", (username, pw_hash, role))
        self.conn.commit()

    def delete_user(self, username: str) -> None:
        self.conn.execute("DELETE FROM demo_users WHERE username=?", (username,))
        self.conn.execute("DELETE FROM permissions WHERE username=?", (username,))
        self.conn.commit()

    def users(self) -> List[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM demo_users ORDER BY username")]

    def save_permission(self, resource: str, username: str, perms: set) -> None:
        self.conn.execute("INSERT INTO permissions VALUES(?,?,?) ON CONFLICT(resource,username) DO UPDATE SET "
                          "perms=excluded.perms", (resource, username, ",".join(sorted(perms))))
        self.conn.commit()

    def permissions(self) -> List[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM permissions")]

    def reset_all(self) -> None:
        with self.conn:
            for t in ("processes", "history", "settings", "sample_configs", "demo_users", "permissions"):
                self.conn.execute(f"DELETE FROM {t}")
