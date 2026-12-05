"""Notification Model for user alerts and smart reminders."""

from typing import Any

from core.database import get_connection


class NotificationModel:
    """Reads and marks user notifications."""

    @staticmethod
    def get_for_user(user_id: int, limit: int = 8) -> list[dict[str, Any]]:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT * FROM notifications
                WHERE user_id = ?
                ORDER BY is_read ASC, id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def count_unread(user_id: int) -> int:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (user_id,),
            ).fetchone()
            return row[0]
        finally:
            conn.close()

    @staticmethod
    def mark_all_read(user_id: int) -> None:
        conn = get_connection()
        try:
            conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
            conn.commit()
        finally:
            conn.close()
