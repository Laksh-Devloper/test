"""
Storage service – persists TenantApplication data as an SQLite database.
"""

import sqlite3
import json
import os
from pathlib import Path
from typing import Optional

from models.tenant import TenantApplication

DB_PATH = os.getenv("STORAGE_DB", str(Path(__file__).parent.parent / "data" / "tenant_applications.db"))


def _get_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS applications (
            application_id TEXT PRIMARY KEY,
            data TEXT NOT NULL
        )
    ''')
    conn.commit()
    return conn


def save_application(app: TenantApplication) -> str:
    """Save (or overwrite) an application to the local SQLite database."""
    conn = _get_db()
    with conn:
        conn.execute(
            '''INSERT OR REPLACE INTO applications (application_id, data) VALUES (?, ?)''',
            (app.application_id, app.model_dump_json())
        )
    conn.close()
    return app.application_id


def load_application(application_id: str) -> Optional[TenantApplication]:
    """Load an application from the local DB by ID."""
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('SELECT data FROM applications WHERE application_id = ?', (application_id,))
    row = cur.fetchone()
    conn.close()
    
    if not row:
        return None
        
    data = json.loads(row[0])
    return TenantApplication(**data)


def list_applications() -> list[str]:
    """Return a list of all application IDs from DB."""
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('SELECT application_id FROM applications')
    rows = cur.fetchall()
    conn.close()
    return [r[0] for r in rows]


def delete_application(application_id: str) -> bool:
    """Delete an application by ID."""
    conn = _get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM applications WHERE application_id = ?', (application_id,))
    deleted = cur.rowcount > 0
    conn.commit()
    conn.close()
    return deleted
