"""User and Session Model."""

import re
import secrets
from datetime import datetime, timedelta
from typing import Any

import config
from core.database import get_connection, hash_password, verify_password


class UserModel:
    """Data access and business rules for users and authentication sessions."""

    @staticmethod
    def find_by_id(user_id: int) -> dict[str, Any] | None:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT id, full_name, username, email, role, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def authenticate(identifier: str, password: str) -> dict[str, Any] | None:
        """Authenticate by username or email and verify password hash."""
        clean_id = identifier.strip()
        if not clean_id or not password:
            return None
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT id, full_name, username, email, password_hash, role, created_at
                FROM users
                WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)
                """,
                (clean_id, clean_id),
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                return None
            user = dict(row)
            user.pop("password_hash", None)
            return user
        finally:
            conn.close()

    @staticmethod
    def register(full_name: str, username: str, email: str, password: str) -> tuple[bool, str, int | None]:
        """Validate and register a standard library member ('user')."""
        full_name = full_name.strip()
        username = username.strip()
        email = email.strip().lower()

        if len(full_name) < 2:
            return False, "Ad Soyad en az 2 karakter olmalıdır.", None
        if not re.match(r"^[a-zA-Z0-9_.-]{3,30}$", username):
            return False, "Kullanıcı adı 3-30 karakter arası olmalı ve sadece harf, rakam, _, ., - içermelidir.", None
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            return False, "Geçerli bir e-posta adresi giriniz.", None
        if len(password) < 6:
            return False, "Şifre en az 6 karakter olmalıdır.", None

        conn = get_connection()
        try:
            existing = conn.execute(
                "SELECT id, username, email FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
                (username, email),
            ).fetchone()
            if existing:
                if existing["username"].lower() == username.lower():
                    return False, "Bu kullanıcı adı zaten kullanılıyor.", None
                return False, "Bu e-posta adresi zaten kayıtlı.", None

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur = conn.execute(
                """
                INSERT INTO users (full_name, username, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, 'user', ?)
                """,
                (full_name, username, email, hash_password(password), now_str),
            )
            conn.commit()
            return True, "Kayıt başarılı! Şimdi giriş yapabilirsiniz.", cur.lastrowid
        finally:
            conn.close()

    @staticmethod
    def create_session(user_id: int) -> tuple[str, str]:
        """Create a persistent session and CSRF token for an authenticated user."""
        sid = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        now = datetime.now()
        expires = now + timedelta(hours=config.SESSION_DURATION_HOURS)
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM sessions WHERE expires_at < ?",
                (now.strftime("%Y-%m-%d %H:%M:%S"),),
            )
            conn.execute(
                """
                INSERT INTO sessions (id, user_id, csrf_token, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    user_id,
                    csrf_token,
                    expires.strftime("%Y-%m-%d %H:%M:%S"),
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            conn.commit()
            return sid, csrf_token
        finally:
            conn.close()

    @staticmethod
    def get_session_user(session_id: str | None) -> dict[str, Any] | None:
        """Return user dict + csrf_token if session exists and is not expired."""
        if not session_id:
            return None
        conn = get_connection()
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            row = conn.execute(
                """
                SELECT u.id, u.full_name, u.username, u.email, u.role, u.created_at, s.csrf_token
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.id = ? AND s.expires_at >= ?
                """,
                (session_id, now_str),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def delete_session(session_id: str | None) -> None:
        if not session_id:
            return
        conn = get_connection()
        try:
            conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def list_users_with_stats() -> list[dict[str, Any]]:
        """List all registered users with their active and total loan counts."""
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT
                    u.id, u.full_name, u.username, u.email, u.role, u.created_at,
                    SUM(CASE WHEN l.status IN ('borrowed', 'pending_return') THEN 1 ELSE 0 END) AS active_loans,
                    SUM(CASE WHEN l.status = 'pending_borrow' THEN 1 ELSE 0 END) AS pending_requests,
                    COUNT(l.id) AS total_loans
                FROM users u
                LEFT JOIN loan_requests l ON l.user_id = u.id
                GROUP BY u.id
                ORDER BY u.role ASC, u.created_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
