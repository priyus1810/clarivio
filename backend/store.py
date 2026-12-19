"""Thread-safe persistent SQLite store for CLARIVIO Backend state and users.

Stores registered users, guest sessions, user-scoped projects, attachments,
deliverable checklists, clarification answers, design selections, and custom
briefs on disk across Backend restarts without requiring external DB drivers.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import threading
from typing import Any
from uuid import uuid4

BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = (
    Path("/tmp/clarivio_backend.db")
    if os.getenv("VERCEL")
    else (BACKEND_DIR / ".local_data" / "clarivio_backend.db")
)

_ALLOWED_EXTRA_COLUMNS = frozenset(
    {
        "custom_checklists_json",
        "design_selection_json",
        "clarification_answers_json",
        "custom_brief_json",
    }
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _keystream_xor(data: bytes, root_key: bytes, nonce: bytes) -> bytes:
    """Apply counter-mode SHA-256 keystream XOR without external crypto packages."""
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hashlib.sha256(
            root_key + nonce + counter.to_bytes(4, "big")
        ).digest()
        chunk_len = min(len(block), len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


def _encrypt_secret(value: str, root_key: bytes) -> str:
    """Encrypt a plaintext provider credential using Encrypt-then-MAC (v1)."""
    clean = value.strip()
    if not clean:
        return ""
    nonce = secrets.token_bytes(16)
    ciphertext = _keystream_xor(clean.encode("utf-8"), root_key, nonce)
    mac = hmac.new(
        root_key, b"enc:v1:" + nonce + ciphertext, hashlib.sha256
    ).digest()
    return f"enc:v1:{nonce.hex()}:{ciphertext.hex()}:{mac.hex()}"


def _decrypt_secret(stored: str, root_key: bytes) -> str | None:
    """Decrypt an enc:v1 secret or transparently read legacy plaintext secrets."""
    if not isinstance(stored, str):
        return None
    clean = stored.strip()
    if not clean:
        return None
    if not clean.startswith("enc:v1:"):
        return clean
    parts = clean.split(":")
    if len(parts) != 5:
        return None
    try:
        nonce = bytes.fromhex(parts[2])
        ciphertext = bytes.fromhex(parts[3])
        tag = bytes.fromhex(parts[4])
    except ValueError:
        return None
    expected_tag = hmac.new(
        root_key, b"enc:v1:" + nonce + ciphertext, hashlib.sha256
    ).digest()
    if not hmac.compare_digest(expected_tag, tag):
        return None
    try:
        return _keystream_xor(ciphertext, root_key, nonce).decode("utf-8")
    except UnicodeDecodeError:
        return None


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
    )
    return f"{salt.hex()}:{digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or ":" not in stored_hash:
        return False
    salt_hex, digest_hex = stored_hash.split(":", 1)
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    candidate = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
    )
    return hmac.compare_digest(candidate, expected)


def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "userId": row["user_id"],
        "fullName": row["full_name"],
        "username": row["username"],
        "email": row["email"],
        "contactNumber": row["contact_number"],
        "profilePicture": row["profile_picture"],
        "preferredLanguage": row["preferred_language"],
        "themePreference": row["theme_preference"],
        "isGuest": bool(row["is_guest"]),
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


class BackendStore:
    """Persistent SQLite-backed repository for Backend users and project state."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        raw_path = db_path or os.getenv("CLARIVIO_BACKEND_DB_PATH") or DEFAULT_DB_PATH
        self.db_path = Path(raw_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._root_key = self._load_or_create_root_key()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL DEFAULT '',
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    contact_number TEXT NOT NULL DEFAULT '',
                    profile_picture TEXT NOT NULL DEFAULT '',
                    preferred_language TEXT NOT NULL DEFAULT 'English',
                    theme_preference TEXT NOT NULL DEFAULT 'light',
                    password_hash TEXT NOT NULL DEFAULT '',
                    is_guest INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    project_title TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'In Progress',
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    latest_record_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_projects_user
                    ON projects(user_id, updated_at DESC);

                CREATE TABLE IF NOT EXISTS project_extras (
                    project_id TEXT PRIMARY KEY,
                    custom_checklists_json TEXT,
                    design_selection_json TEXT,
                    clarification_answers_json TEXT,
                    custom_brief_json TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS client_requests (
                    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    sender TEXT NOT NULL DEFAULT 'client',
                    original_message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, message_id)
                );

                CREATE TABLE IF NOT EXISTS analysis_reports (
                    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    report_version INTEGER NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    clarity_score INTEGER NOT NULL DEFAULT 0,
                    overall_level TEXT NOT NULL DEFAULT 'missing',
                    model_used TEXT NOT NULL DEFAULT '',
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(project_id, report_version)
                );

                CREATE TABLE IF NOT EXISTS requirements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    report_version INTEGER NOT NULL,
                    req_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    evidence_json TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS deliverables (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    deliverable_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'features',
                    client_confirmed INTEGER NOT NULL DEFAULT 0,
                    freelancer_completed INTEGER NOT NULL DEFAULT 0,
                    origin TEXT NOT NULL DEFAULT 'ai_suggested',
                    evidence_json TEXT NOT NULL DEFAULT '[]',
                    is_custom INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    UNIQUE(project_id, deliverable_id)
                );

                CREATE TABLE IF NOT EXISTS design_concepts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    concept_id TEXT NOT NULL,
                    report_version INTEGER NOT NULL DEFAULT 1,
                    batch_number INTEGER NOT NULL DEFAULT 1,
                    name TEXT NOT NULL,
                    is_saved INTEGER NOT NULL DEFAULT 0,
                    is_user_edited INTEGER NOT NULL DEFAULT 0,
                    image_status TEXT NOT NULL DEFAULT 'pending',
                    image_url TEXT,
                    concept_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(project_id, concept_id)
                );

                CREATE TABLE IF NOT EXISTS scope_changes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    report_version INTEGER NOT NULL,
                    change_id TEXT NOT NULL,
                    change_type TEXT NOT NULL,
                    area TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    previous_statement TEXT,
                    new_statement_json TEXT NOT NULL DEFAULT '{}',
                    impact_note TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS analysis_cache (
                    cache_key TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_preferences (
                    user_id TEXT PRIMARY KEY,
                    preferences_json TEXT NOT NULL DEFAULT '{}',
                    secrets_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS server_secrets (
                    key_name TEXT PRIMARY KEY,
                    key_value TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
                    ON auth_sessions(user_id, revoked);

                CREATE TABLE IF NOT EXISTS background_jobs (
                    job_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL DEFAULT '',
                    project_id TEXT NOT NULL DEFAULT '',
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_project
                    ON background_jobs(project_id, updated_at DESC);
                """
            )
            self._conn.commit()

    def _load_or_create_root_key(self) -> bytes:
        env_secret = os.getenv("CLARIVIO_SECRET_KEY", "").strip()
        if env_secret:
            return hashlib.sha256(env_secret.encode("utf-8")).digest()
        with self._lock:
            row = self._conn.execute(
                "SELECT key_value FROM server_secrets WHERE key_name = 'root'"
            ).fetchone()
            if row is not None and row["key_value"]:
                try:
                    return bytes.fromhex(str(row["key_value"]))
                except ValueError:
                    pass
            generated_hex = secrets.token_hex(32)
            self._conn.execute(
                """
                INSERT INTO server_secrets (key_name, key_value, created_at)
                VALUES ('root', ?, ?)
                ON CONFLICT(key_name) DO UPDATE SET key_value = excluded.key_value
                """,
                (generated_hex, _utc_now_iso()),
            )
            self._conn.commit()
            return bytes.fromhex(generated_hex)

    # ------------------------------------------------------------------
    # Users & Auth
    # ------------------------------------------------------------------
    def create_user(
        self,
        *,
        full_name: str,
        username: str,
        email: str,
        password: str,
        contact_number: str = "",
    ) -> dict[str, Any]:
        clean_name = full_name.strip()
        clean_username = username.strip()
        clean_email = email.strip().lower()
        if not clean_name or not clean_username or not clean_email or not password:
            raise ValueError("Full name, username, email, and password are required.")

        now = _utc_now_iso()
        user_id = f"usr_{uuid4().hex[:12]}"
        password_hash = _hash_password(password)

        with self._lock:
            existing = self._conn.execute(
                """
                SELECT email, username FROM users
                WHERE LOWER(email) = ? OR LOWER(username) = ?
                """,
                (clean_email, clean_username.lower()),
            ).fetchone()
            if existing is not None:
                if existing["email"].lower() == clean_email:
                    raise ValueError("An account with this email already exists.")
                raise ValueError("This username is already taken.")

            self._conn.execute(
                """
                INSERT INTO users (
                    user_id, full_name, username, email, contact_number,
                    profile_picture, preferred_language, theme_preference,
                    password_hash, is_guest, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, '', 'English', 'light', ?, 0, ?, ?)
                """,
                (
                    user_id,
                    clean_name,
                    clean_username,
                    clean_email,
                    contact_number.strip(),
                    password_hash,
                    now,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            return _row_to_user(row)

    def authenticate_user(self, *, email: str, password: str) -> dict[str, Any]:
        clean_email = email.strip().lower()
        if not clean_email or not password:
            raise ValueError("Email and password are required.")

        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = ? AND is_guest = 0",
                (clean_email,),
            ).fetchone()
            if row is None or not _verify_password(password, row["password_hash"]):
                raise ValueError("Invalid email or password.")
            return _row_to_user(row)

    def ensure_guest_user(self, user_id: str = "guest") -> dict[str, Any]:
        now = _utc_now_iso()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO users (
                        user_id, full_name, username, email, contact_number,
                        profile_picture, preferred_language, theme_preference,
                        password_hash, is_guest, created_at, updated_at
                    ) VALUES (?, 'Guest', 'Guest', '', '', '', 'English', 'light', '', 1, ?, ?)
                    """,
                    (user_id, now, now),
                )
                self._conn.commit()
                row = self._conn.execute(
                    "SELECT * FROM users WHERE user_id = ?", (user_id,)
                ).fetchone()
            return _row_to_user(row)

    def update_user(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                if user_id == "guest":
                    now = _utc_now_iso()
                    self._conn.execute(
                        """
                        INSERT INTO users (
                            user_id, full_name, username, email, contact_number,
                            profile_picture, preferred_language, theme_preference,
                            password_hash, is_guest, created_at, updated_at
                        ) VALUES ('guest', 'Guest', 'Guest', '', '', '', 'English', 'light', '', 1, ?, ?)
                        """,
                        (now, now),
                    )
                    self._conn.commit()
                    row = self._conn.execute(
                        "SELECT * FROM users WHERE user_id = 'guest'"
                    ).fetchone()
                else:
                    raise KeyError(f"User '{user_id}' not found.")

            next_username = str(updates.get("username") or row["username"]).strip()
            next_email = str(
                updates["email"] if "email" in updates and updates["email"] is not None else row["email"]
            ).strip().lower()

            if next_username.lower() != row["username"].lower():
                dup = self._conn.execute(
                    "SELECT user_id FROM users WHERE LOWER(username) = ? AND user_id != ?",
                    (next_username.lower(), user_id),
                ).fetchone()
                if dup is not None:
                    raise ValueError("This username is already taken.")

            if next_email and next_email != row["email"].lower():
                dup_email = self._conn.execute(
                    "SELECT user_id FROM users WHERE LOWER(email) = ? AND user_id != ?",
                    (next_email, user_id),
                ).fetchone()
                if dup_email is not None:
                    raise ValueError("An account with this email already exists.")

            now = _utc_now_iso()
            self._conn.execute(
                """
                UPDATE users SET
                    full_name = ?,
                    username = ?,
                    email = ?,
                    contact_number = ?,
                    profile_picture = ?,
                    preferred_language = ?,
                    theme_preference = ?,
                    updated_at = ?
                WHERE user_id = ?
                """,
                (
                    str(updates.get("fullName") or row["full_name"]).strip(),
                    next_username,
                    next_email,
                    str(
                        updates["contactNumber"]
                        if "contactNumber" in updates and updates["contactNumber"] is not None
                        else row["contact_number"]
                    ).strip(),
                    str(
                        updates["profilePicture"]
                        if "profilePicture" in updates and updates["profilePicture"] is not None
                        else row["profile_picture"]
                    ),
                    str(updates.get("preferredLanguage") or row["preferred_language"]),
                    str(updates.get("themePreference") or row["theme_preference"]),
                    now,
                    user_id,
                ),
            )
            self._conn.commit()
            updated_row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            return _row_to_user(updated_row)

    # ------------------------------------------------------------------
    # Projects & Workflow Metadata
    # ------------------------------------------------------------------
    def upsert_project(
        self,
        *,
        project_id: str,
        user_id: str = "guest",
        project_title: str | None = None,
        status: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
        latest_record: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()

            if existing is None:
                title = project_title or "Untitled Project"
                proj_status = status or "In Progress"
                att_json = json.dumps(attachments or [])
                rec_json = json.dumps(latest_record) if latest_record is not None else None
                created = (latest_record or {}).get("created_at") or now
                self._conn.execute(
                    """
                    INSERT INTO projects (
                        project_id, user_id, project_title, status,
                        attachments_json, latest_record_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        user_id or "guest",
                        title,
                        proj_status,
                        att_json,
                        rec_json,
                        created,
                        now,
                    ),
                )
            else:
                title = project_title if project_title is not None else existing["project_title"]
                proj_status = status if status is not None else existing["status"]
                att_json = (
                    json.dumps(attachments)
                    if attachments is not None
                    else existing["attachments_json"]
                )
                rec_json = (
                    json.dumps(latest_record)
                    if latest_record is not None
                    else existing["latest_record_json"]
                )
                owner = user_id or existing["user_id"]
                self._conn.execute(
                    """
                    UPDATE projects SET
                        user_id = ?,
                        project_title = ?,
                        status = ?,
                        attachments_json = ?,
                        latest_record_json = ?,
                        updated_at = ?
                    WHERE project_id = ?
                    """,
                    (owner, title, proj_status, att_json, rec_json, now, project_id),
                )
            self._conn.commit()
            return self._read_project_locked(project_id)

    def _read_project_locked(self, project_id: str) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM projects WHERE project_id = ?", (project_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"Project '{project_id}' not found.")
        return {
            "project_id": row["project_id"],
            "user_id": row["user_id"],
            "project_title": row["project_title"],
            "status": row["status"],
            "attachments": json.loads(row["attachments_json"] or "[]"),
            "latest_record": (
                json.loads(row["latest_record_json"])
                if row["latest_record_json"]
                else None
            ),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if row is None:
                return None
            return self._read_project_locked(project_id)

    def list_projects(self, user_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if user_id:
                rows = self._conn.execute(
                    "SELECT project_id FROM projects WHERE user_id = ? ORDER BY updated_at DESC",
                    (user_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT project_id FROM projects ORDER BY updated_at DESC"
                ).fetchall()
            return [self._read_project_locked(r["project_id"]) for r in rows]

    def set_extra(self, project_id: str, column: str, value: Any) -> None:
        if column not in _ALLOWED_EXTRA_COLUMNS:
            raise ValueError(f"Unsupported extra column '{column}'.")
        now = _utc_now_iso()
        serialized = json.dumps(value) if value is not None else None
        with self._lock:
            existing = self._conn.execute(
                "SELECT project_id FROM project_extras WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if existing is None:
                self._conn.execute(
                    f"INSERT INTO project_extras (project_id, {column}, updated_at) VALUES (?, ?, ?)",
                    (project_id, serialized, now),
                )
            else:
                self._conn.execute(
                    f"UPDATE project_extras SET {column} = ?, updated_at = ? WHERE project_id = ?",
                    (serialized, now, project_id),
                )
            self._conn.commit()

    def get_extra(self, project_id: str, column: str, default: Any = None) -> Any:
        if column not in _ALLOWED_EXTRA_COLUMNS:
            raise ValueError(f"Unsupported extra column '{column}'.")
        with self._lock:
            row = self._conn.execute(
                f"SELECT {column} FROM project_extras WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if row is None or row[column] is None:
                return default
            return json.loads(row[column])

    # ------------------------------------------------------------------
    # Relational Analysis Tables & Persistent Analysis Cache
    # ------------------------------------------------------------------
    def sync_analysis_snapshot(self, project_id: str, formatted: dict[str, Any]) -> None:
        """Persist versioned report, messages, requirements, deliverables, concepts & scope."""
        version = int(formatted.get("analysis_version") or 1)
        now = _utc_now_iso()
        analyzed_at = str(formatted.get("analyzed_at") or now)
        clarity = formatted.get("clarity") or {}
        clarity_score = int(clarity.get("overall_score") or 0)
        overall_level = str(clarity.get("overall_level") or "missing")
        summary = str(formatted.get("summary") or "")
        model_used = str(formatted.get("model_used") or "")
        report_json = json.dumps(formatted)

        with self._lock:
            for msg in formatted.get("message_history") or []:
                mid = str(msg.get("message_id") or "")
                text = str(msg.get("text") or "")
                sender = str(msg.get("sender") or "client")
                if not mid or not text:
                    continue
                self._conn.execute(
                    """
                    INSERT INTO client_requests (
                        project_id, message_id, sender, original_message, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(project_id, message_id) DO UPDATE SET
                        original_message = excluded.original_message,
                        sender = excluded.sender
                    """,
                    (project_id, mid, sender, text, str(msg.get("timestamp") or analyzed_at)),
                )

            if formatted.get("design") is not None or formatted.get("project_brief") is not None:
                self._conn.execute(
                    """
                    INSERT INTO analysis_reports (
                        project_id, report_version, summary, clarity_score,
                        overall_level, model_used, report_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project_id, report_version) DO UPDATE SET
                        summary = excluded.summary,
                        clarity_score = excluded.clarity_score,
                        overall_level = excluded.overall_level,
                        model_used = excluded.model_used,
                        report_json = excluded.report_json,
                        created_at = excluded.created_at
                    """,
                    (
                        project_id,
                        version,
                        summary,
                        clarity_score,
                        overall_level,
                        model_used,
                        report_json,
                        analyzed_at,
                    ),
                )

            self._conn.execute(
                "DELETE FROM requirements WHERE project_id = ? AND report_version = ?",
                (project_id, version),
            )
            for req in formatted.get("requirements") or []:
                self._conn.execute(
                    """
                    INSERT INTO requirements (
                        project_id, report_version, req_id, category, title,
                        description, status, evidence_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        version,
                        str(req.get("id") or ""),
                        str(req.get("category") or "general"),
                        str(req.get("title") or ""),
                        str(req.get("description") or ""),
                        str(req.get("status") or "unclear"),
                        json.dumps(req.get("evidence") or []),
                    ),
                )

            for deliv in formatted.get("deliverables") or []:
                did = str(deliv.get("id") or "")
                if not did:
                    continue
                is_custom = 1 if (deliv.get("origin") == "user_custom" or did.startswith("custom_")) else 0
                self._conn.execute(
                    """
                    INSERT INTO deliverables (
                        project_id, deliverable_id, title, description, category,
                        client_confirmed, freelancer_completed, origin, evidence_json,
                        is_custom, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project_id, deliverable_id) DO UPDATE SET
                        title = excluded.title,
                        description = excluded.description,
                        category = excluded.category,
                        client_confirmed = excluded.client_confirmed,
                        freelancer_completed = excluded.freelancer_completed,
                        origin = excluded.origin,
                        evidence_json = excluded.evidence_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        project_id,
                        did,
                        str(deliv.get("title") or ""),
                        str(deliv.get("description") or ""),
                        str(deliv.get("category") or "features"),
                        1 if deliv.get("client_confirmed") else 0,
                        1 if deliv.get("freelancer_completed") else 0,
                        str(deliv.get("origin") or "ai_suggested"),
                        json.dumps(deliv.get("client_evidence") or []),
                        is_custom,
                        now,
                    ),
                )

            design = formatted.get("design") or {}
            for concept in design.get("concepts") or []:
                cid = str(concept.get("concept_id") or "")
                if not cid:
                    continue
                self._conn.execute(
                    """
                    INSERT INTO design_concepts (
                        project_id, concept_id, report_version, batch_number,
                        name, is_saved, is_user_edited, image_status, image_url,
                        concept_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project_id, concept_id) DO UPDATE SET
                        report_version = excluded.report_version,
                        batch_number = excluded.batch_number,
                        name = excluded.name,
                        is_saved = excluded.is_saved,
                        is_user_edited = excluded.is_user_edited,
                        image_status = excluded.image_status,
                        image_url = excluded.image_url,
                        concept_json = excluded.concept_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        project_id,
                        cid,
                        int(concept.get("report_version") or version),
                        int(concept.get("batch_number") or 1),
                        str(concept.get("name") or ""),
                        1 if concept.get("is_saved") else 0,
                        1 if concept.get("is_user_edited") else 0,
                        str(concept.get("image_status") or "pending"),
                        concept.get("image_url"),
                        json.dumps(concept),
                        now,
                    ),
                )

            comparison = formatted.get("comparison") or {}
            self._conn.execute(
                "DELETE FROM scope_changes WHERE project_id = ? AND report_version = ?",
                (project_id, version),
            )
            for sc in comparison.get("scope_changes") or []:
                self._conn.execute(
                    """
                    INSERT INTO scope_changes (
                        project_id, report_version, change_id, change_type, area,
                        summary, previous_statement, new_statement_json, impact_note
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        version,
                        str(sc.get("change_id") or ""),
                        str(sc.get("change_type") or "modified"),
                        str(sc.get("area") or "features"),
                        str(sc.get("summary") or ""),
                        sc.get("previous_statement"),
                        json.dumps(sc.get("new_statement") or {}),
                        str(sc.get("impact_note") or ""),
                    ),
                )

            self._conn.commit()

    def get_project_history(self, project_id: str) -> dict[str, Any] | None:
        """Read full conversation history and archived report versions from SQLite."""
        with self._lock:
            msg_rows = self._conn.execute(
                "SELECT message_id, sender, original_message, created_at FROM client_requests WHERE project_id = ? ORDER BY request_id ASC",
                (project_id,),
            ).fetchall()
            report_rows = self._conn.execute(
                "SELECT report_version, summary, clarity_score, report_json, created_at FROM analysis_reports WHERE project_id = ? ORDER BY report_version ASC",
                (project_id,),
            ).fetchall()
            if not report_rows and not msg_rows:
                return None

            summaries = []
            latest_analysis = None
            for row in report_rows:
                parsed = json.loads(row["report_json"])
                latest_analysis = parsed
                design_concepts = (parsed.get("design") or {}).get("concepts") or []
                scope_changes = (parsed.get("comparison") or {}).get("scope_changes") or []
                summaries.append(
                    {
                        "report_version": row["report_version"],
                        "analyzed_at": row["created_at"],
                        "summary": row["summary"],
                        "clarity_score": row["clarity_score"],
                        "total_requirements": len(parsed.get("requirements") or []),
                        "total_concepts": len(design_concepts),
                        "scope_changes_count": len(scope_changes),
                        "has_project_brief": parsed.get("project_brief") is not None,
                    }
                )
            message_history = [
                {
                    "message_id": r["message_id"],
                    "sender": r["sender"],
                    "text": r["original_message"],
                    "timestamp": r["created_at"],
                }
                for r in msg_rows
            ]
            return {
                "project_id": project_id,
                "total_reports": len(summaries),
                "message_history": message_history,
                "reports": summaries,
                "latest_analysis": latest_analysis,
            }

    def get_report_version(self, project_id: str, version: int) -> dict[str, Any] | None:
        """Read a specific historical report version from SQLite."""
        with self._lock:
            row = self._conn.execute(
                "SELECT report_json FROM analysis_reports WHERE project_id = ? AND report_version = ?",
                (project_id, version),
            ).fetchone()
            return json.loads(row["report_json"]) if row is not None else None

    def toggle_deliverable_status_in_db(
        self,
        project_id: str,
        deliverable_id: str,
        *,
        client_confirmed: bool | None = None,
        freelancer_completed: bool | None = None,
    ) -> dict[str, Any] | None:
        """Update status flags for custom or SQLite-stored deliverables cleanly."""
        with self._lock:
            extra_row = self._conn.execute(
                "SELECT custom_checklists_json FROM project_extras WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            updated_item: dict[str, Any] | None = None
            now = _utc_now_iso()

            if extra_row is not None and extra_row["custom_checklists_json"]:
                custom_items = json.loads(extra_row["custom_checklists_json"])
                for item in custom_items:
                    if item.get("id") == deliverable_id:
                        if client_confirmed is not None:
                            item["client_confirmed"] = client_confirmed
                            if client_confirmed and item.get("origin") == "ai_suggested":
                                item["origin"] = "client_confirmed"
                        if freelancer_completed is not None:
                            item["freelancer_completed"] = freelancer_completed
                        updated_item = dict(item)
                        break
                if updated_item is not None:
                    self._conn.execute(
                        "UPDATE project_extras SET custom_checklists_json = ?, updated_at = ? WHERE project_id = ?",
                        (json.dumps(custom_items), now, project_id),
                    )

            row = self._conn.execute(
                "SELECT * FROM deliverables WHERE project_id = ? AND deliverable_id = ?",
                (project_id, deliverable_id),
            ).fetchone()
            if row is not None:
                next_cc = (
                    (1 if client_confirmed else 0)
                    if client_confirmed is not None
                    else row["client_confirmed"]
                )
                next_fc = (
                    (1 if freelancer_completed else 0)
                    if freelancer_completed is not None
                    else row["freelancer_completed"]
                )
                self._conn.execute(
                    "UPDATE deliverables SET client_confirmed = ?, freelancer_completed = ?, updated_at = ? WHERE project_id = ? AND deliverable_id = ?",
                    (next_cc, next_fc, now, project_id, deliverable_id),
                )
                if updated_item is None:
                    updated_item = {
                        "id": row["deliverable_id"],
                        "title": row["title"],
                        "description": row["description"],
                        "category": row["category"],
                        "client_confirmed": bool(next_cc),
                        "freelancer_completed": bool(next_fc),
                        "origin": row["origin"],
                        "client_evidence": json.loads(row["evidence_json"] or "[]"),
                    }

            self._conn.commit()
            return updated_item

    def get_cached_analysis(self, cache_key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT result_json FROM analysis_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            return json.loads(row["result_json"]) if row is not None else None

    def set_cached_analysis(
        self, cache_key: str, model_name: str, result: dict[str, Any]
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO analysis_cache (cache_key, model_name, result_json, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    result_json = excluded.result_json,
                    created_at = excluded.created_at
                """,
                (cache_key, model_name, json.dumps(result), _utc_now_iso()),
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Extended User Preferences, Security, Storage & Integrations
    # ------------------------------------------------------------------
    @staticmethod
    def _default_preferences(user_row: sqlite3.Row | None = None) -> dict[str, Any]:
        lang = str(user_row["preferred_language"]) if user_row is not None else "English"
        theme = str(user_row["theme_preference"]) if user_row is not None else "light"
        return {
            "ai": {
                "responseStyle": "Professional",
                "creativityLevel": 0.3,
                "responseLength": "Balanced",
                "preferredLanguage": lang or "English",
                "modelName": "qwen3.5:4b",
                "contextAwareness": True,
                "rememberPreviousMessages": True,
                "evidenceStrictMode": True,
                "defaultBehavior": "Extract evidence-backed requirements and highlight unclear details without assuming facts.",
            },
            "appearance": {
                "themeMode": theme if theme in {"light", "dark", "system"} else "light",
                "accentColor": "#6d1f35",
                "fontSize": "medium",
                "interfaceDensity": "comfortable",
                "reduceAnimations": False,
            },
            "updatedAt": None,
        }

    @staticmethod
    def _deep_merge_dicts(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
        merged = dict(base)
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = BackendStore._deep_merge_dicts(merged[key], value)
            elif value is not None:
                merged[key] = value
        return merged

    @staticmethod
    def _mask_secret(secret: str) -> str:
        clean = secret.strip()
        if not clean:
            return ""
        if len(clean) <= 6:
            return "••••"
        return f"{clean[:3]}••••{clean[-4:]}"

    def _ensure_user_row_locked(
        self, user_id: str, *, allow_hydrate: bool = False
    ) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is not None:
            return row
        if user_id == "guest" or allow_hydrate:
            now = _utc_now_iso()
            is_guest = 1 if user_id == "guest" else 0
            display_name = "Guest" if is_guest else "Clarivio User"
            username = "Guest" if is_guest else user_id
            email = "" if is_guest else f"{user_id}@session.local"
            self._conn.execute(
                """
                INSERT OR IGNORE INTO users (
                    user_id, full_name, username, email, contact_number,
                    profile_picture, preferred_language, theme_preference,
                    password_hash, is_guest, created_at, updated_at
                ) VALUES (?, ?, ?, ?, '', '', 'English', 'light', '', ?, ?, ?)
                """,
                (user_id, display_name, username, email, is_guest, now, now),
            )
            self._conn.commit()
            hydrated = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if hydrated is not None:
                return hydrated
        raise KeyError(f"User '{user_id}' not found.")

    def ensure_user_exists(self, user_id: str) -> None:
        """Ensure an authenticated user_id has a backing row in this instance's SQLite store."""
        clean_id = (user_id or "").strip()
        if not clean_id:
            return
        with self._lock:
            self._ensure_user_row_locked(clean_id, allow_hydrate=True)

    def get_user_preferences(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            user_row = self._ensure_user_row_locked(user_id)
            defaults = self._default_preferences(user_row)
            pref_row = self._conn.execute(
                "SELECT preferences_json, updated_at FROM user_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if pref_row is None:
                return defaults
            stored = json.loads(pref_row["preferences_json"] or "{}")
            merged = self._deep_merge_dicts(defaults, stored)
            # Keep language/theme synchronized with users table if changed there
            merged["ai"]["preferredLanguage"] = str(
                user_row["preferred_language"] or merged["ai"]["preferredLanguage"]
            )
            merged["updatedAt"] = pref_row["updated_at"]
            return merged

    def save_user_preferences(
        self, user_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        with self._lock:
            user_row = self._ensure_user_row_locked(user_id)
            defaults = self._default_preferences(user_row)
            pref_row = self._conn.execute(
                "SELECT preferences_json FROM user_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            existing = (
                json.loads(pref_row["preferences_json"] or "{}")
                if pref_row is not None
                else {}
            )
            merged = self._deep_merge_dicts(self._deep_merge_dicts(defaults, existing), updates)
            now = _utc_now_iso()
            merged["updatedAt"] = now

            next_lang = str(
                merged.get("ai", {}).get("preferredLanguage")
                or user_row["preferred_language"]
                or "English"
            )
            next_theme = str(
                merged.get("appearance", {}).get("themeMode")
                or user_row["theme_preference"]
                or "light"
            )
            if next_theme not in {"light", "dark", "system"}:
                next_theme = "light"
                merged["appearance"]["themeMode"] = "light"

            self._conn.execute(
                """
                INSERT INTO user_preferences (user_id, preferences_json, secrets_json, updated_at)
                VALUES (?, ?, '{}', ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    preferences_json = excluded.preferences_json,
                    updated_at = excluded.updated_at
                """,
                (user_id, json.dumps(merged), now),
            )
            self._conn.execute(
                """
                UPDATE users SET preferred_language = ?, theme_preference = ?, updated_at = ?
                WHERE user_id = ?
                """,
                (next_lang, next_theme, now, user_id),
            )
            self._conn.commit()
            return merged

    def change_user_password(
        self, user_id: str, *, current_password: str, new_password: str
    ) -> None:
        clean_new = new_password.strip()
        if len(clean_new) < 6:
            raise ValueError("New password must be at least 6 characters long.")
        with self._lock:
            user_row = self._ensure_user_row_locked(user_id)
            if bool(user_row["is_guest"]) or user_id == "guest":
                raise ValueError(
                    "Guest sessions do not use a password. Create or sign in to a registered account."
                )
            if not _verify_password(current_password, user_row["password_hash"]):
                raise ValueError("Current password is incorrect.")
            new_hash = _hash_password(clean_new)
            now = _utc_now_iso()
            self._conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                (new_hash, now, user_id),
            )
            self._conn.commit()

    def _delete_project_rows_locked(self, project_id: str) -> None:
        for table in (
            "project_extras",
            "client_requests",
            "analysis_reports",
            "requirements",
            "deliverables",
            "design_concepts",
            "scope_changes",
            "projects",
        ):
            self._conn.execute(
                f"DELETE FROM {table} WHERE project_id = ?", (project_id,)
            )

    def delete_user_project(
        self, user_id: str, project_id: str, generated_images_dir: Path | None = None
    ) -> bool:
        deleted_images_dir = None
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id, user_id FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if row is None or row["user_id"] != user_id:
                raise KeyError(f"Project '{project_id}' not found for user '{user_id}'.")
            self._delete_project_rows_locked(project_id)
            self._conn.commit()

        if generated_images_dir is not None:
            safe_seg = "".join(
                ch if ch.isalnum() or ch in "._-" else "_" for ch in project_id.strip()
            ).strip("_")
            if safe_seg:
                candidate = (generated_images_dir / safe_seg).resolve()
                if candidate.exists() and candidate.is_relative_to(generated_images_dir.resolve()):
                    for f in candidate.iterdir():
                        if f.is_file():
                            f.unlink(missing_ok=True)
                    try:
                        candidate.rmdir()
                    except OSError:
                        pass
                    deleted_images_dir = str(candidate)
        return deleted_images_dir is not None or True

    def clear_project_chat_history(self, user_id: str, project_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id, user_id, latest_record_json FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if row is None or row["user_id"] != user_id:
                raise KeyError(f"Project '{project_id}' not found for user '{user_id}'.")
            cur = self._conn.execute(
                "DELETE FROM client_requests WHERE project_id = ?", (project_id,)
            )
            cleared_count = int(cur.rowcount or 0)
            if row["latest_record_json"]:
                latest = json.loads(row["latest_record_json"])
                latest["message_history"] = []
                self._conn.execute(
                    "UPDATE projects SET latest_record_json = ?, updated_at = ? WHERE project_id = ?",
                    (json.dumps(latest), _utc_now_iso(), project_id),
                )
            self._conn.commit()
            return cleared_count

    def delete_project_attachment(
        self, user_id: str, project_id: str, attachment_id: str
    ) -> list[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id, user_id, attachments_json, latest_record_json FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if row is None or row["user_id"] != user_id:
                raise KeyError(f"Project '{project_id}' not found for user '{user_id}'.")
            attachments = json.loads(row["attachments_json"] or "[]")
            remaining = [
                att
                for att in attachments
                if str(att.get("id") or att.get("name")) != attachment_id
            ]
            latest = (
                json.loads(row["latest_record_json"])
                if row["latest_record_json"]
                else None
            )
            if latest is not None:
                latest["attachments"] = remaining
            self._conn.execute(
                """
                UPDATE projects
                SET attachments_json = ?, latest_record_json = ?, updated_at = ?
                WHERE project_id = ?
                """,
                (
                    json.dumps(remaining),
                    json.dumps(latest) if latest is not None else None,
                    _utc_now_iso(),
                    project_id,
                ),
            )
            self._conn.commit()
            return remaining

    def delete_user_account(
        self,
        user_id: str,
        *,
        password: str | None = None,
        generated_images_dir: Path | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            user_row = self._ensure_user_row_locked(user_id)
            if bool(user_row["is_guest"]) or user_id == "guest":
                raise ValueError("Guest sessions cannot be deleted; clear project data instead.")
            if not password or not _verify_password(password, user_row["password_hash"]):
                raise ValueError("Password confirmation is incorrect.")
            proj_rows = self._conn.execute(
                "SELECT project_id FROM projects WHERE user_id = ?", (user_id,)
            ).fetchall()
            project_ids = [str(r["project_id"]) for r in proj_rows]
            for pid in project_ids:
                self._delete_project_rows_locked(pid)
            self._conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (user_id,))
            self._conn.execute("DELETE FROM background_jobs WHERE user_id = ?", (user_id,))
            self._conn.execute("DELETE FROM user_preferences WHERE user_id = ?", (user_id,))
            self._conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            self._conn.commit()

        if generated_images_dir is not None:
            for pid in project_ids:
                safe_seg = "".join(
                    ch if ch.isalnum() or ch in "._-" else "_" for ch in pid.strip()
                ).strip("_")
                if safe_seg:
                    target = (generated_images_dir / safe_seg).resolve()
                    if target.exists() and target.is_relative_to(generated_images_dir.resolve()):
                        for f in target.iterdir():
                            if f.is_file():
                                f.unlink(missing_ok=True)
                        try:
                            target.rmdir()
                        except OSError:
                            pass
        return {"deletedUserId": user_id, "deletedProjectsCount": len(project_ids)}

    def export_user_data(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            user_row = self._ensure_user_row_locked(user_id)
            user_dict = _row_to_user(user_row)
            projects = [
                self._read_project_locked(r["project_id"])
                for r in self._conn.execute(
                    "SELECT project_id FROM projects WHERE user_id = ? ORDER BY updated_at DESC",
                    (user_id,),
                ).fetchall()
            ]
        prefs = self.get_user_preferences(user_id)
        return {
            "exportedAt": _utc_now_iso(),
            "account": user_dict,
            "preferences": prefs,
            "projects": projects,
        }

    def get_storage_summary(
        self, user_id: str, generated_images_dir: Path | None = None
    ) -> dict[str, Any]:
        with self._lock:
            self._ensure_user_row_locked(user_id)
            proj_rows = self._conn.execute(
                """
                SELECT project_id, project_title, status, attachments_json, latest_record_json, updated_at
                FROM projects WHERE user_id = ? ORDER BY updated_at DESC
                """,
                (user_id,),
            ).fetchall()

            project_items: list[dict[str, Any]] = []
            attachment_items: list[dict[str, Any]] = []
            chat_threads: list[dict[str, Any]] = []
            projects_bytes = 0

            for prow in proj_rows:
                pid = str(prow["project_id"])
                latest_str = prow["latest_record_json"] or ""
                att_str = prow["attachments_json"] or "[]"
                reports_rows = self._conn.execute(
                    "SELECT length(report_json) AS sz FROM analysis_reports WHERE project_id = ?",
                    (pid,),
                ).fetchall()
                reports_bytes = sum(int(r["sz"] or 0) for r in reports_rows)
                msg_count_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM client_requests WHERE project_id = ?",
                    (pid,),
                ).fetchone()
                msg_count = int(msg_count_row["cnt"] or 0) if msg_count_row else 0
                row_bytes = len(latest_str.encode("utf-8")) + len(att_str.encode("utf-8")) + reports_bytes
                projects_bytes += row_bytes

                project_items.append(
                    {
                        "projectId": pid,
                        "title": str(prow["project_title"] or "Untitled Project"),
                        "status": str(prow["status"] or "In Progress"),
                        "reportsCount": len(reports_rows),
                        "messagesCount": msg_count,
                        "sizeBytes": row_bytes,
                        "updatedAt": str(prow["updated_at"]),
                    }
                )
                if msg_count > 0:
                    chat_threads.append(
                        {
                            "projectId": pid,
                            "title": str(prow["project_title"] or "Untitled Project"),
                            "messagesCount": msg_count,
                            "updatedAt": str(prow["updated_at"]),
                        }
                    )
                for att in json.loads(att_str):
                    attachment_items.append(
                        {
                            "id": str(att.get("id") or att.get("name") or ""),
                            "name": str(att.get("name") or "attachment"),
                            "sizeBytes": int(att.get("size") or 0),
                            "type": str(att.get("type") or "file"),
                            "projectId": pid,
                            "projectTitle": str(prow["project_title"] or "Untitled Project"),
                        }
                    )

            cache_row = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(length(result_json)), 0) AS sz FROM analysis_cache"
            ).fetchone()
            temp_db_bytes = int(cache_row["sz"] or 0) if cache_row else 0
            temp_cache_entries = int(cache_row["cnt"] or 0) if cache_row else 0

        image_files: list[dict[str, Any]] = []
        generated_images_bytes = 0
        temp_disk_bytes = 0
        if generated_images_dir is not None and generated_images_dir.exists():
            proj_title_map = {p["projectId"]: p["title"] for p in project_items}
            for pid in proj_title_map:
                safe_seg = "".join(
                    ch if ch.isalnum() or ch in "._-" else "_" for ch in pid.strip()
                ).strip("_")
                if not safe_seg:
                    continue
                pdir = generated_images_dir / safe_seg
                if pdir.is_dir():
                    for f in sorted(pdir.iterdir()):
                        if f.is_file():
                            sz = f.stat().st_size
                            generated_images_bytes += sz
                            image_files.append(
                                {
                                    "projectId": pid,
                                    "projectTitle": proj_title_map[pid],
                                    "filename": f.name,
                                    "sizeBytes": sz,
                                    "conceptId": f.stem,
                                    "previewUrl": f"/api/projects/{pid}/designs/{f.stem}/image",
                                }
                            )
            cache_dir = generated_images_dir / "_cache"
            if cache_dir.is_dir():
                for f in cache_dir.iterdir():
                    if f.is_file():
                        temp_disk_bytes += f.stat().st_size

        total_bytes = (
            projects_bytes
            + sum(a["sizeBytes"] for a in attachment_items)
            + generated_images_bytes
            + temp_db_bytes
            + temp_disk_bytes
        )
        volume_total_bytes: int | None = None
        volume_free_bytes: int | None = None
        volume_used_bytes: int | None = None
        used_percentage: int | None = None
        try:
            disk = shutil.disk_usage(str(self.db_path.resolve().parent))
            volume_total_bytes = int(disk.total)
            volume_free_bytes = int(disk.free)
            volume_used_bytes = int(disk.used)
            if volume_total_bytes > 0:
                used_percentage = max(
                    0, min(100, round((volume_used_bytes / volume_total_bytes) * 100))
                )
        except OSError:
            pass

        return {
            "totalBytes": total_bytes,
            "capacity": {
                "totalBytes": volume_total_bytes,
                "usedBytes": volume_used_bytes,
                "availableBytes": volume_free_bytes,
                "clarivioBytes": total_bytes,
                "usedPercentage": used_percentage,
            },
            "breakdown": {
                "projectsBytes": projects_bytes,
                "attachmentsBytes": sum(a["sizeBytes"] for a in attachment_items),
                "generatedImagesBytes": generated_images_bytes,
                "temporaryCacheBytes": temp_db_bytes + temp_disk_bytes,
            },
            "projects": project_items,
            "chatThreads": chat_threads,
            "attachments": attachment_items,
            "generatedImages": image_files,
            "tempCacheEntries": temp_cache_entries,
        }

    def clear_temporary_cache(
        self, generated_images_dir: Path | None = None
    ) -> dict[str, int]:
        deleted_files = 0
        freed_bytes = 0
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(length(result_json)), 0) AS sz FROM analysis_cache"
            ).fetchone()
            deleted_entries = int(row["cnt"] or 0) if row else 0
            freed_bytes += int(row["sz"] or 0) if row else 0
            self._conn.execute("DELETE FROM analysis_cache")
            self._conn.commit()

        if generated_images_dir is not None:
            cache_dir = (generated_images_dir / "_cache").resolve()
            if cache_dir.is_dir():
                for f in cache_dir.iterdir():
                    if f.is_file():
                        freed_bytes += f.stat().st_size
                        f.unlink(missing_ok=True)
                        deleted_files += 1
        return {
            "deletedCacheEntries": deleted_entries,
            "deletedFiles": deleted_files,
            "freedBytes": freed_bytes,
        }

    def delete_generated_image_file(
        self,
        user_id: str,
        project_id: str,
        filename: str,
        generated_images_dir: Path,
    ) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id, user_id, latest_record_json FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if row is None or row["user_id"] != user_id:
                raise KeyError(f"Project '{project_id}' not found for user '{user_id}'.")

        safe_project = "".join(
            ch if ch.isalnum() or ch in "._-" else "_" for ch in project_id.strip()
        ).strip("_")
        clean_name = Path(filename).name
        if not safe_project or not clean_name or clean_name != filename:
            raise ValueError("Invalid generated image filename.")
        base = generated_images_dir.resolve()
        target = (base / safe_project / clean_name).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise FileNotFoundError(f"Generated image '{clean_name}' was not found.")
        size_bytes = target.stat().st_size
        target.unlink(missing_ok=True)
        return int(size_bytes)

    # ------------------------------------------------------------------
    # Signed Auth Sessions & Background Jobs Persistence
    # ------------------------------------------------------------------
    def issue_session_token(self, user_id: str, ttl_hours: int = 168) -> str:
        """Issue and persist a signed bearer session token bound to a user account."""
        with self._lock:
            self._ensure_user_row_locked(user_id)
            token_id = f"ses-{uuid4().hex[:16]}"
            now_dt = datetime.now(timezone.utc)
            expires_dt = now_dt + timedelta(hours=max(1, ttl_hours))
            claims = json.dumps(
                {
                    "uid": user_id,
                    "exp": int(expires_dt.timestamp()),
                    "n": secrets.token_urlsafe(12),
                },
                separators=(",", ":"),
            ).encode("utf-8")
            payload_b64 = base64.urlsafe_b64encode(claims).decode("ascii").rstrip("=")
            sig = hmac.new(
                self._root_key,
                f"{token_id}.{payload_b64}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            token = f"clv_{token_id}.{payload_b64}.{sig}"
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            self._conn.execute(
                """
                INSERT INTO auth_sessions (
                    token_id, token_hash, user_id, created_at, expires_at, revoked
                )
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    token_id,
                    token_hash,
                    user_id,
                    now_dt.isoformat(),
                    expires_dt.isoformat(),
                ),
            )
            self._conn.commit()
            return token

    def verify_session_token(self, token: str) -> str | None:
        """Validate token signature, revocation flag, expiry, and backing user."""
        if not isinstance(token, str):
            return None
        clean = token.strip()
        if not clean.startswith("clv_"):
            return None
        parts = clean.split(".")
        if len(parts) != 3:
            return None
        token_id = parts[0][4:]
        payload_part, sig_hex = parts[1], parts[2]
        if not token_id or not payload_part or not sig_hex:
            return None
        token_hash = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT s.user_id, s.token_hash, s.expires_at, s.revoked
                FROM auth_sessions s
                WHERE s.token_id = ?
                """,
                (token_id,),
            ).fetchone()
            if row is not None:
                if int(row["revoked"] or 0) != 0:
                    return None
                if not hmac.compare_digest(token_hash, str(row["token_hash"])):
                    return None
                expected_new = hmac.new(
                    self._root_key,
                    f"{token_id}.{payload_part}".encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()
                expected_legacy = hmac.new(
                    self._root_key,
                    f"{token_id}.{row['user_id']}.{payload_part}".encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()
                if not (
                    hmac.compare_digest(expected_new, sig_hex)
                    or hmac.compare_digest(expected_legacy, sig_hex)
                ):
                    return None
                try:
                    expires_at = datetime.fromisoformat(str(row["expires_at"]))
                except ValueError:
                    return None
                if expires_at <= datetime.now(timezone.utc):
                    return None
                uid = str(row["user_id"])
                self._ensure_user_row_locked(uid, allow_hydrate=True)
                return uid

            # Stateless verification across serverless instances sharing CLARIVIO_SECRET_KEY
            expected_sig = hmac.new(
                self._root_key,
                f"{token_id}.{payload_part}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected_sig, sig_hex):
                return None
            try:
                padded = payload_part + "=" * (-len(payload_part) % 4)
                claims = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
                uid = str(claims.get("uid") or "").strip()
                exp_ts = int(claims.get("exp") or 0)
            except Exception:
                return None
            if not uid or exp_ts <= int(datetime.now(timezone.utc).timestamp()):
                return None
            self._ensure_user_row_locked(uid, allow_hydrate=True)
            return uid

    def revoke_session_token(self, token: str) -> bool:
        """Revoke an active bearer session token."""
        clean = (token or "").strip()
        if not clean:
            return False
        token_hash = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ? AND revoked = 0",
                (token_hash,),
            )
            if int(cur.rowcount or 0) == 0 and clean.startswith("clv_"):
                parts = clean.split(".")
                if len(parts) == 3 and parts[0][4:]:
                    now_iso = _utc_now_iso()
                    self._conn.execute(
                        """
                        INSERT OR IGNORE INTO auth_sessions (
                            token_id, token_hash, user_id, created_at, expires_at, revoked
                        ) VALUES (?, ?, 'revoked', ?, ?, 1)
                        """,
                        (parts[0][4:], token_hash, now_iso, now_iso),
                    )
            self._conn.commit()
            return True

    def issue_account_credential_token(self, user_id: str) -> str | None:
        """Issue an HMAC-signed account credential snapshot (hashed password only) for stateless container login recovery."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None or bool(row["is_guest"]) or not row["password_hash"]:
                return None
            clean_email = str(row["email"] or "").strip().lower()
            if not clean_email or clean_email.endswith("@session.local"):
                return None
            profile_pic = str(row["profile_picture"] or "")
            if len(profile_pic) > 2048:
                profile_pic = ""
            claims = json.dumps(
                {
                    "uid": str(row["user_id"]),
                    "fn": str(row["full_name"] or ""),
                    "un": str(row["username"] or ""),
                    "em": clean_email,
                    "cn": str(row["contact_number"] or ""),
                    "pp": profile_pic,
                    "pl": str(row["preferred_language"] or "English"),
                    "tp": str(row["theme_preference"] or "light"),
                    "ph": str(row["password_hash"]),
                    "ca": str(row["created_at"] or ""),
                    "ua": str(row["updated_at"] or ""),
                },
                separators=(",", ":"),
            ).encode("utf-8")
            payload_b64 = base64.urlsafe_b64encode(claims).decode("ascii").rstrip("=")
            sig = hmac.new(
                self._root_key,
                f"clv_acct_1.{payload_b64}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            return f"clv_acct_1.{payload_b64}.{sig}"

    def rehydrate_user_from_credential_token(
        self, token: str, *, email_hint: str = ""
    ) -> bool:
        """Verify an HMAC-signed credential snapshot and restore a missing or placeholder user row."""
        if not isinstance(token, str):
            return False
        clean = token.strip()
        if not clean.startswith("clv_acct_1."):
            return False
        parts = clean.split(".")
        if len(parts) != 3:
            return False
        payload_part, sig_hex = parts[1], parts[2]
        if not payload_part or not sig_hex:
            return False
        expected_sig = hmac.new(
            self._root_key,
            f"clv_acct_1.{payload_part}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, sig_hex):
            return False
        try:
            padded = payload_part + "=" * (-len(payload_part) % 4)
            claims = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        except Exception:
            return False
        uid = str(claims.get("uid") or "").strip()
        clean_email = str(claims.get("em") or "").strip().lower()
        clean_username = str(claims.get("un") or "").strip()
        clean_name = str(claims.get("fn") or clean_username or "Clarivio User").strip()
        password_hash = str(claims.get("ph") or "").strip()
        if (
            not uid
            or uid == "guest"
            or not clean_email
            or clean_email.endswith("@session.local")
            or not clean_username
            or ":" not in password_hash
        ):
            return False
        if email_hint and clean_email != email_hint.strip().lower():
            return False

        now = _utc_now_iso()
        created_at = str(claims.get("ca") or now)
        updated_at = str(claims.get("ua") or now)
        contact_number = str(claims.get("cn") or "")
        profile_picture = str(claims.get("pp") or "")
        preferred_language = str(claims.get("pl") or "English")
        theme_preference = str(claims.get("tp") or "light")

        with self._lock:
            existing_by_id = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (uid,)
            ).fetchone()
            existing_by_email = self._conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = ? AND is_guest = 0",
                (clean_email,),
            ).fetchone()

            if existing_by_id is None and existing_by_email is None:
                dup_username = self._conn.execute(
                    "SELECT user_id FROM users WHERE LOWER(username) = ?",
                    (clean_username.lower(),),
                ).fetchone()
                if dup_username is not None:
                    return False
                self._conn.execute(
                    """
                    INSERT INTO users (
                        user_id, full_name, username, email, contact_number,
                        profile_picture, preferred_language, theme_preference,
                        password_hash, is_guest, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        uid,
                        clean_name,
                        clean_username,
                        clean_email,
                        contact_number,
                        profile_picture,
                        preferred_language,
                        theme_preference,
                        password_hash,
                        created_at,
                        updated_at,
                    ),
                )
                self._conn.commit()
                return True

            target = existing_by_id or existing_by_email
            if target is not None and str(target["user_id"]) == uid:
                is_placeholder = (
                    not str(target["password_hash"] or "").strip()
                    or str(target["email"] or "").strip().lower().endswith("@session.local")
                )
                is_newer = updated_at > str(target["updated_at"] or "")
                if is_placeholder or is_newer:
                    self._conn.execute(
                        """
                        UPDATE users SET
                            full_name = ?,
                            username = ?,
                            email = ?,
                            contact_number = ?,
                            profile_picture = CASE WHEN ? != '' THEN ? ELSE profile_picture END,
                            preferred_language = ?,
                            theme_preference = ?,
                            password_hash = ?,
                            is_guest = 0,
                            updated_at = ?
                        WHERE user_id = ?
                        """,
                        (
                            clean_name,
                            clean_username,
                            clean_email,
                            contact_number,
                            profile_picture,
                            profile_picture,
                            preferred_language,
                            theme_preference,
                            password_hash,
                            updated_at,
                            uid,
                        ),
                    )
                    self._conn.commit()
                return True
            return False

    def upsert_background_job(
        self, job_payload: dict[str, Any], *, user_id: str = ""
    ) -> None:
        """Persist current job status snapshot in SQLite so jobs survive restarts."""
        job_id = str(job_payload.get("job_id") or "").strip()
        if not job_id:
            return
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO background_jobs (
                    job_id, user_id, project_id, job_type, status, payload_json, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    user_id = CASE WHEN excluded.user_id != '' THEN excluded.user_id ELSE background_jobs.user_id END,
                    project_id = CASE WHEN excluded.project_id != '' THEN excluded.project_id ELSE background_jobs.project_id END,
                    status = excluded.status,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    job_id,
                    user_id or str(job_payload.get("user_id") or ""),
                    str(job_payload.get("project_id") or ""),
                    str(job_payload.get("job_type") or ""),
                    str(job_payload.get("status") or "queued"),
                    json.dumps(job_payload),
                    _utc_now_iso(),
                ),
            )
            self._conn.commit()

    def get_background_job(self, job_id: str) -> dict[str, Any] | None:
        """Retrieve a persisted job snapshot if present in SQLite."""
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json, user_id FROM background_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if row is None or not row["payload_json"]:
                return None
            payload = json.loads(row["payload_json"])
            if row["user_id"] and not payload.get("user_id"):
                payload["user_id"] = row["user_id"]
            return payload

    def mark_stale_jobs_failed(
        self, reason: str = "Background job was interrupted by a server restart."
    ) -> int:
        """Mark previously queued/running jobs as failed when booting a new worker."""
        now = _utc_now_iso()
        with self._lock:
            rows = self._conn.execute(
                "SELECT job_id, payload_json FROM background_jobs WHERE status IN ('queued', 'running')"
            ).fetchall()
            updated_count = 0
            for row in rows:
                try:
                    payload = json.loads(row["payload_json"] or "{}")
                except Exception:
                    payload = {"job_id": row["job_id"]}
                payload["status"] = "failed"
                payload["stage"] = "failed"
                payload["error"] = reason
                payload["message"] = reason
                payload["finished_at"] = now
                self._conn.execute(
                    """
                    UPDATE background_jobs
                    SET status = 'failed', payload_json = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (json.dumps(payload), now, row["job_id"]),
                )
                updated_count += 1
            if updated_count:
                self._conn.commit()
            return updated_count

    def _decrypt_secrets_map(self, raw_json: str | None) -> dict[str, str]:
        if not raw_json:
            return {}
        try:
            raw_map = json.loads(raw_json)
        except Exception:
            return {}
        if not isinstance(raw_map, dict):
            return {}
        resolved: dict[str, str] = {}
        for key, value in raw_map.items():
            if not isinstance(value, str):
                continue
            plain = _decrypt_secret(value, self._root_key)
            if plain:
                resolved[str(key)] = plain
        return resolved

    def count_secret_owners(self) -> int:
        """Count distinct users with at least one persisted integration credential."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT secrets_json FROM user_preferences WHERE secrets_json IS NOT NULL AND secrets_json != '{}'"
            ).fetchall()
            return sum(1 for r in rows if self._decrypt_secrets_map(r["secrets_json"]))

    def get_integration_secrets_raw(self, user_id: str) -> dict[str, str]:
        with self._lock:
            self._ensure_user_row_locked(user_id)
            row = self._conn.execute(
                "SELECT secrets_json FROM user_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            return self._decrypt_secrets_map(row["secrets_json"] if row else None)

    def list_all_integration_secrets_raw(self) -> dict[str, str]:
        """Return merged non-empty decrypted provider credentials persisted across users."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT secrets_json FROM user_preferences WHERE secrets_json IS NOT NULL AND secrets_json != '{}'"
            ).fetchall()
            merged: dict[str, str] = {}
            for row in rows:
                for key, value in self._decrypt_secrets_map(row["secrets_json"]).items():
                    merged[key] = value
            return merged

    def save_integration_secret(
        self, user_id: str, provider_id: str, secret_value: str | None
    ) -> dict[str, str]:
        with self._lock:
            user_row = self._ensure_user_row_locked(user_id)
            defaults = json.dumps(self._default_preferences(user_row))
            row = self._conn.execute(
                "SELECT secrets_json FROM user_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            plaintext_map = self._decrypt_secrets_map(row["secrets_json"] if row else None)
            if secret_value is None or not secret_value.strip():
                plaintext_map.pop(provider_id, None)
            else:
                plaintext_map[provider_id] = secret_value.strip()
            encrypted_map = {
                k: _encrypt_secret(v, self._root_key)
                for k, v in plaintext_map.items()
                if v.strip()
            }
            now = _utc_now_iso()
            self._conn.execute(
                """
                INSERT INTO user_preferences (user_id, preferences_json, secrets_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    secrets_json = excluded.secrets_json,
                    updated_at = excluded.updated_at
                """,
                (user_id, defaults, json.dumps(encrypted_map), now),
            )
            self._conn.commit()
            return {
                k: self._mask_secret(v)
                for k, v in plaintext_map.items()
                if v
            }

