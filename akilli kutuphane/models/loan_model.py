"""Loan Request & Admin Approval Workflow Model."""

from datetime import datetime, timedelta
from typing import Any

import config
from core.database import db_transaction, get_connection


class LoanModel:
    """Manages borrow requests, return requests, and mandatory admin approvals."""

    STATUS_LABELS = {
        "pending_borrow": "Ödünç Onayı Bekliyor",
        "borrowed": "Ödünç Alındı",
        "pending_return": "İade Onayı Bekliyor",
        "returned": "İade Edildi",
        "rejected": "Reddedildi",
    }

    @staticmethod
    def get_user_book_active_loan(user_id: int, book_id: int) -> dict[str, Any] | None:
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT * FROM loan_requests
                WHERE user_id = ? AND book_id = ?
                  AND status IN ('pending_borrow', 'borrowed', 'pending_return')
                ORDER BY id DESC
                LIMIT 1
                """,
                (user_id, book_id),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def request_borrow(user_id: int, book_id: int, user_note: str = "") -> tuple[bool, str]:
        """Create a borrow request waiting for admin approval."""
        clean_note = user_note.strip()[:300]
        with db_transaction() as conn:
            book = conn.execute(
                "SELECT id, title, available_copies FROM books WHERE id = ?",
                (book_id,),
            ).fetchone()
            if not book:
                return False, "Kitap bulunamadı."
            if book["available_copies"] <= 0:
                return False, "Bu kitabın şu anda müsait kopyası bulunmamaktadır."

            existing = conn.execute(
                """
                SELECT status FROM loan_requests
                WHERE user_id = ? AND book_id = ?
                  AND status IN ('pending_borrow', 'borrowed', 'pending_return')
                """,
                (user_id, book_id),
            ).fetchone()
            if existing:
                label = LoanModel.STATUS_LABELS.get(existing["status"], existing["status"])
                return False, f"Bu kitap için zaten aktif bir kaydınız var ({label})."

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                INSERT INTO loan_requests (user_id, book_id, status, requested_at, user_note)
                VALUES (?, ?, 'pending_borrow', ?, ?)
                """,
                (user_id, book_id, now_str, clean_note),
            )
            return (
                True,
                f"'{book['title']}' için ödünç alma talebiniz oluşturuldu. Yönetici onayı bekleniyor.",
            )

    @staticmethod
    def request_return(loan_id: int, user_id: int, user_note: str = "") -> tuple[bool, str]:
        """Submit a return request for an active borrowed book (requires admin approval)."""
        clean_note = user_note.strip()[:300]
        with db_transaction() as conn:
            row = conn.execute(
                """
                SELECT l.*, b.title
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                WHERE l.id = ? AND l.user_id = ?
                """,
                (loan_id, user_id),
            ).fetchone()
            if not row:
                return False, "Ödünç kaydı bulunamadı."
            if row["status"] != "borrowed":
                return False, "Yalnızca şu an ödünçte olan kitaplar için iade talebi oluşturulabilir."

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            combined_note = clean_note if clean_note else row["user_note"]
            conn.execute(
                """
                UPDATE loan_requests
                SET status = 'pending_return', return_requested_at = ?, user_note = ?
                WHERE id = ?
                """,
                (now_str, combined_note, loan_id),
            )
            return (
                True,
                f"'{row['title']}' için iade talebiniz alındı. Yönetici onayladığında iade tamamlanacaktır.",
            )

    @staticmethod
    def approve_borrow(
        loan_id: int,
        admin_id: int,
        loan_days: int = config.DEFAULT_LOAN_DAYS,
        admin_note: str = "",
    ) -> tuple[bool, str]:
        """Admin approves a borrow request and atomically decrements available copies."""
        days = max(1, min(90, int(loan_days)))
        clean_note = admin_note.strip()[:300] or "Yönetici tarafından onaylandı."

        with db_transaction() as conn:
            loan = conn.execute(
                """
                SELECT l.*, b.title, b.available_copies
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                WHERE l.id = ?
                """,
                (loan_id,),
            ).fetchone()
            if not loan:
                return False, "Talep bulunamadı."
            if loan["status"] != "pending_borrow":
                return False, "Bu talep artık ödünç onayı beklemiyor."
            if loan["available_copies"] <= 0:
                return False, "Kitabın müsait stoğu kalmadığı için onaylanamıyor."

            now = datetime.now()
            now_str = now.strftime("%Y-%m-%d %H:%M:%S")
            due_str = (now + timedelta(days=days)).strftime("%Y-%m-%d")

            updated = conn.execute(
                """
                UPDATE books
                SET available_copies = available_copies - 1
                WHERE id = ? AND available_copies > 0
                """,
                (loan["book_id"],),
            )
            if updated.rowcount == 0:
                return False, "Stok güncellenemedi; müsait kopya yok."

            conn.execute(
                """
                UPDATE loan_requests
                SET status = 'borrowed', approved_at = ?, due_date = ?,
                    admin_note = ?, processed_by = ?
                WHERE id = ?
                """,
                (now_str, due_str, clean_note, admin_id, loan_id),
            )
            conn.execute(
                """
                INSERT INTO notifications (user_id, title, message, level, is_read, created_at)
                VALUES (?, ?, ?, 'success', 0, ?)
                """,
                (
                    loan["user_id"],
                    "Ödünç Talebiniz Onaylandı",
                    f"'{loan['title']}' kitabı için ödünç talebiniz onaylandı. Son teslim tarihi: {due_str}.",
                    now_str,
                ),
            )
            return True, f"'{loan['title']}' ödünç talebi onaylandı (Son teslim: {due_str})."

    @staticmethod
    def reject_borrow(loan_id: int, admin_id: int, admin_note: str = "") -> tuple[bool, str]:
        """Admin rejects a pending borrow request."""
        clean_note = admin_note.strip()[:300] or "Talep yönetici tarafından reddedildi."
        with db_transaction() as conn:
            loan = conn.execute(
                """
                SELECT l.*, b.title
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                WHERE l.id = ?
                """,
                (loan_id,),
            ).fetchone()
            if not loan:
                return False, "Talep bulunamadı."
            if loan["status"] != "pending_borrow":
                return False, "Yalnızca bekleyen ödünç talepleri reddedilebilir."

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                UPDATE loan_requests
                SET status = 'rejected', admin_note = ?, processed_by = ?
                WHERE id = ?
                """,
                (clean_note, admin_id, loan_id),
            )
            conn.execute(
                """
                INSERT INTO notifications (user_id, title, message, level, is_read, created_at)
                VALUES (?, ?, ?, 'danger', 0, ?)
                """,
                (
                    loan["user_id"],
                    "Ödünç Talebiniz Reddedildi",
                    f"'{loan['title']}' ödünç talebiniz reddedildi. Not: {clean_note}",
                    now_str,
                ),
            )
            return True, f"'{loan['title']}' ödünç talebi reddedildi."

    @staticmethod
    def approve_return(loan_id: int, admin_id: int, admin_note: str = "") -> tuple[bool, str]:
        """Admin approves a pending return request and restores book stock."""
        clean_note = admin_note.strip()[:300] or "Kitap sağlam şekilde teslim alındı."
        with db_transaction() as conn:
            loan = conn.execute(
                """
                SELECT l.*, b.title
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                WHERE l.id = ?
                """,
                (loan_id,),
            ).fetchone()
            if not loan:
                return False, "İade kaydı bulunamadı."
            if loan["status"] != "pending_return":
                return False, "Bu kayıt iade onayı beklemiyor."

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                UPDATE books
                SET available_copies = MIN(total_copies, available_copies + 1)
                WHERE id = ?
                """,
                (loan["book_id"],),
            )
            conn.execute(
                """
                UPDATE loan_requests
                SET status = 'returned', returned_at = ?, admin_note = ?, processed_by = ?
                WHERE id = ?
                """,
                (now_str, clean_note, admin_id, loan_id),
            )
            conn.execute(
                """
                INSERT INTO notifications (user_id, title, message, level, is_read, created_at)
                VALUES (?, ?, ?, 'success', 0, ?)
                """,
                (
                    loan["user_id"],
                    "İade Talebiniz Onaylandı",
                    f"'{loan['title']}' kitabının iadesi yönetici tarafından onaylandı. Teşekkür ederiz!",
                    now_str,
                ),
            )
            return True, f"'{loan['title']}' iadesi onaylandı ve stok güncellendi."

    @staticmethod
    def reject_return(loan_id: int, admin_id: int, admin_note: str = "") -> tuple[bool, str]:
        """Admin rejects a return request (e.g., book not yet physically returned), reverting to 'borrowed'."""
        clean_note = admin_note.strip()[:300] or "Fiziksel teslim henüz doğrulanamadı."
        with db_transaction() as conn:
            loan = conn.execute(
                """
                SELECT l.*, b.title
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                WHERE l.id = ?
                """,
                (loan_id,),
            ).fetchone()
            if not loan:
                return False, "Kayıt bulunamadı."
            if loan["status"] != "pending_return":
                return False, "Yalnızca iade onayı bekleyen kayıtlar reddedilebilir."

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                UPDATE loan_requests
                SET status = 'borrowed', return_requested_at = NULL, admin_note = ?, processed_by = ?
                WHERE id = ?
                """,
                (clean_note, admin_id, loan_id),
            )
            conn.execute(
                """
                INSERT INTO notifications (user_id, title, message, level, is_read, created_at)
                VALUES (?, ?, ?, 'warning', 0, ?)
                """,
                (
                    loan["user_id"],
                    "İade Onayı Bekletildi / Reddedildi",
                    f"'{loan['title']}' iade talebiniz onaylanmadı: {clean_note}",
                    now_str,
                ),
            )
            return True, f"'{loan['title']}' iade talebi reddedildi; kitap ödünçte kalmaya devam ediyor."

    @staticmethod
    def get_user_loans(user_id: int) -> list[dict[str, Any]]:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT
                    l.*,
                    b.title AS book_title, b.author AS book_author, b.isbn, b.shelf_code, b.cover_color,
                    b.category
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                WHERE l.user_id = ?
                ORDER BY
                    CASE l.status
                        WHEN 'pending_return' THEN 1
                        WHEN 'borrowed' THEN 2
                        WHEN 'pending_borrow' THEN 3
                        WHEN 'returned' THEN 4
                        ELSE 5
                    END,
                    l.id DESC
                """,
                (user_id,),
            ).fetchall()
            return [LoanModel._enrich_loan(dict(r)) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def get_admin_loans(status_filter: str | None = None) -> list[dict[str, Any]]:
        conn = get_connection()
        try:
            where_sql = ""
            params: list[Any] = []
            if status_filter and status_filter in LoanModel.STATUS_LABELS:
                where_sql = "WHERE l.status = ?"
                params.append(status_filter)

            rows = conn.execute(
                f"""
                SELECT
                    l.*,
                    b.title AS book_title, b.author AS book_author, b.shelf_code,
                    b.available_copies, b.total_copies,
                    u.full_name AS user_full_name, u.username AS user_username, u.email AS user_email
                FROM loan_requests l
                JOIN books b ON b.id = l.book_id
                JOIN users u ON u.id = l.user_id
                {where_sql}
                ORDER BY
                    CASE l.status
                        WHEN 'pending_borrow' THEN 1
                        WHEN 'pending_return' THEN 2
                        WHEN 'borrowed' THEN 3
                        WHEN 'returned' THEN 4
                        ELSE 5
                    END,
                    l.id DESC
                """,
                params,
            ).fetchall()
            return [LoanModel._enrich_loan(dict(r)) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def get_pending_counts() -> dict[str, int]:
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'pending_borrow' THEN 1 ELSE 0 END) AS pending_borrow,
                    SUM(CASE WHEN status = 'pending_return' THEN 1 ELSE 0 END) AS pending_return
                FROM loan_requests
                """
            ).fetchone()
            pb = row["pending_borrow"] or 0
            pr = row["pending_return"] or 0
            return {"pending_borrow": pb, "pending_return": pr, "total_pending": pb + pr}
        finally:
            conn.close()

    @staticmethod
    def get_dashboard_stats() -> dict[str, Any]:
        conn = get_connection()
        try:
            book_stats = conn.execute(
                """
                SELECT
                    COUNT(*) AS book_titles,
                    COALESCE(SUM(total_copies), 0) AS total_copies,
                    COALESCE(SUM(available_copies), 0) AS available_copies
                FROM books
                """
            ).fetchone()

            user_count = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'user'").fetchone()[0]

            loan_stats = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'pending_borrow' THEN 1 ELSE 0 END) AS pending_borrow,
                    SUM(CASE WHEN status = 'pending_return' THEN 1 ELSE 0 END) AS pending_return,
                    SUM(CASE WHEN status IN ('borrowed', 'pending_return') THEN 1 ELSE 0 END) AS active_loans,
                    SUM(CASE WHEN status = 'returned' THEN 1 ELSE 0 END) AS completed_returns
                FROM loan_requests
                """
            ).fetchone()

            today_str = datetime.now().strftime("%Y-%m-%d")
            overdue_count = conn.execute(
                """
                SELECT COUNT(*) FROM loan_requests
                WHERE status IN ('borrowed', 'pending_return')
                  AND due_date IS NOT NULL AND due_date < ?
                """,
                (today_str,),
            ).fetchone()[0]

            categories = conn.execute(
                """
                SELECT category, COUNT(*) AS title_count, SUM(total_copies) AS copy_count
                FROM books
                GROUP BY category
                ORDER BY copy_count DESC
                """
            ).fetchall()

            return {
                "book_titles": book_stats["book_titles"],
                "total_copies": book_stats["total_copies"],
                "available_copies": book_stats["available_copies"],
                "member_count": user_count,
                "pending_borrow": loan_stats["pending_borrow"] or 0,
                "pending_return": loan_stats["pending_return"] or 0,
                "active_loans": loan_stats["active_loans"] or 0,
                "completed_returns": loan_stats["completed_returns"] or 0,
                "overdue_count": overdue_count,
                "categories": [dict(c) for c in categories],
            }
        finally:
            conn.close()

    @staticmethod
    def _enrich_loan(loan: dict[str, Any]) -> dict[str, Any]:
        loan["status_label"] = LoanModel.STATUS_LABELS.get(loan["status"], loan["status"])
        loan["is_overdue"] = False
        loan["days_delta"] = None

        if loan.get("due_date") and loan["status"] in ("borrowed", "pending_return"):
            today = datetime.now().date()
            due = datetime.strptime(loan["due_date"], "%Y-%m-%d").date()
            delta = (due - today).days
            loan["days_delta"] = delta
            if delta < 0:
                loan["is_overdue"] = True
        return loan
