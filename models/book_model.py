"""Book Model with smart search, filtering, stock safety, and recommendations."""

from datetime import datetime
from typing import Any

from core.database import db_transaction, get_connection


class BookModel:
    """Data access and smart catalog logic for library books."""

    COVER_PALETTE = [
        "#1e3a8a",
        "#0f766e",
        "#7c2d12",
        "#4338ca",
        "#991b1b",
        "#15803d",
        "#b45309",
        "#0369a1",
    ]

    @staticmethod
    def search_books(
        query: str = "",
        category: str = "",
        only_available: bool = False,
        sort: str = "newest",
    ) -> list[dict[str, Any]]:
        """Search books by title/author/ISBN/shelf and sort by popularity, newest, or title."""
        conn = get_connection()
        try:
            conditions = []
            params: list[Any] = []

            clean_q = query.strip()
            if clean_q:
                like = f"%{clean_q}%"
                conditions.append(
                    "(b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ? OR b.shelf_code LIKE ? OR b.description LIKE ?)"
                )
                params.extend([like, like, like, like, like])

            if category.strip():
                conditions.append("b.category = ?")
                params.append(category.strip())

            if only_available:
                conditions.append("b.available_copies > 0")

            where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

            order_map = {
                "popular": "borrow_count DESC, b.id DESC",
                "title": "b.title COLLATE NOCASE ASC",
                "year_desc": "b.publication_year DESC, b.title ASC",
                "newest": "b.id DESC",
            }
            order_sql = order_map.get(sort, order_map["newest"])

            rows = conn.execute(
                f"""
                SELECT
                    b.*,
                    COUNT(CASE WHEN l.status IN ('borrowed', 'pending_return', 'returned') THEN 1 END) AS borrow_count
                FROM books b
                LEFT JOIN loan_requests l ON l.book_id = b.id
                {where_clause}
                GROUP BY b.id
                ORDER BY {order_sql}
                """,
                params,
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def get_categories() -> list[str]:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT DISTINCT category FROM books ORDER BY category ASC").fetchall()
            return [r["category"] for r in rows]
        finally:
            conn.close()

    @staticmethod
    def get_by_id(book_id: int) -> dict[str, Any] | None:
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT
                    b.*,
                    COUNT(CASE WHEN l.status IN ('borrowed', 'pending_return', 'returned') THEN 1 END) AS borrow_count
                FROM books b
                LEFT JOIN loan_requests l ON l.book_id = b.id
                WHERE b.id = ?
                GROUP BY b.id
                """,
                (book_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def get_smart_recommendations(
        user_id: int | None = None,
        exclude_book_id: int | None = None,
        preferred_category: str | None = None,
        limit: int = 4,
    ) -> list[dict[str, Any]]:
        """Recommend relevant books based on user history, current category, or popularity."""
        conn = get_connection()
        try:
            excluded_ids: set[int] = set()
            if exclude_book_id is not None:
                excluded_ids.add(exclude_book_id)

            favorite_categories: list[str] = []
            if preferred_category:
                favorite_categories.append(preferred_category)

            if user_id is not None:
                # Exclude books user currently has borrowed or pending
                held = conn.execute(
                    """
                    SELECT book_id FROM loan_requests
                    WHERE user_id = ? AND status IN ('pending_borrow', 'borrowed', 'pending_return')
                    """,
                    (user_id,),
                ).fetchall()
                excluded_ids.update(r["book_id"] for r in held)

                # Infer top categories from user's past loan activity
                fav_rows = conn.execute(
                    """
                    SELECT b.category, COUNT(*) AS cnt
                    FROM loan_requests l
                    JOIN books b ON b.id = l.book_id
                    WHERE l.user_id = ?
                    GROUP BY b.category
                    ORDER BY cnt DESC
                    LIMIT 3
                    """,
                    (user_id,),
                ).fetchall()
                for r in fav_rows:
                    if r["category"] not in favorite_categories:
                        favorite_categories.append(r["category"])

            rows = conn.execute(
                """
                SELECT
                    b.*,
                    COUNT(CASE WHEN l.status IN ('borrowed', 'pending_return', 'returned') THEN 1 END) AS borrow_count
                FROM books b
                LEFT JOIN loan_requests l ON l.book_id = b.id
                GROUP BY b.id
                """
            ).fetchall()

            candidates = [dict(r) for r in rows if r["id"] not in excluded_ids]

            def score(book: dict[str, Any]) -> tuple[int, int, int, int]:
                cat_rank = 0
                if book["category"] in favorite_categories:
                    cat_rank = len(favorite_categories) - favorite_categories.index(book["category"])
                avail_flag = 1 if book["available_copies"] > 0 else 0
                return (cat_rank, avail_flag, book["borrow_count"], book["id"])

            candidates.sort(key=score, reverse=True)
            return candidates[:limit]
        finally:
            conn.close()

    @staticmethod
    def create_book(data: dict[str, Any]) -> tuple[bool, str, int | None]:
        """Validate and insert a new book into the library catalog."""
        valid, msg, cleaned = BookModel._validate_book_payload(data)
        if not valid:
            return False, msg, None

        conn = get_connection()
        try:
            existing = conn.execute("SELECT id FROM books WHERE isbn = ?", (cleaned["isbn"],)).fetchone()
            if existing:
                return False, "Bu ISBN numarasına sahip bir kitap zaten mevcut.", None

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur = conn.execute(
                """
                INSERT INTO books (
                    title, author, isbn, category, publication_year, page_count,
                    total_copies, available_copies, shelf_code, description, cover_color, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cleaned["title"],
                    cleaned["author"],
                    cleaned["isbn"],
                    cleaned["category"],
                    cleaned["publication_year"],
                    cleaned["page_count"],
                    cleaned["total_copies"],
                    cleaned["total_copies"],
                    cleaned["shelf_code"],
                    cleaned["description"],
                    cleaned["cover_color"],
                    now_str,
                ),
            )
            conn.commit()
            return True, f"'{cleaned['title']}' kitabı kütüphaneye eklendi.", cur.lastrowid
        finally:
            conn.close()

    @staticmethod
    def update_book(book_id: int, data: dict[str, Any]) -> tuple[bool, str]:
        """Update book details while preserving active borrowed copy consistency."""
        valid, msg, cleaned = BookModel._validate_book_payload(data)
        if not valid:
            return False, msg

        with db_transaction() as conn:
            book = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                return False, "Kitap bulunamadı."

            dup_isbn = conn.execute(
                "SELECT id FROM books WHERE isbn = ? AND id != ?",
                (cleaned["isbn"], book_id),
            ).fetchone()
            if dup_isbn:
                return False, "Bu ISBN numarası başka bir kitapta kullanılıyor."

            active_out = conn.execute(
                """
                SELECT COUNT(*) FROM loan_requests
                WHERE book_id = ? AND status IN ('borrowed', 'pending_return')
                """,
                (book_id,),
            ).fetchone()[0]

            if cleaned["total_copies"] < active_out:
                return (
                    False,
                    f"Şu anda {active_out} adet kopya üyelerde ödünçte olduğu için toplam stok {active_out}'dan az olamaz.",
                )

            new_available = cleaned["total_copies"] - active_out
            conn.execute(
                """
                UPDATE books
                SET title = ?, author = ?, isbn = ?, category = ?, publication_year = ?,
                    page_count = ?, total_copies = ?, available_copies = ?, shelf_code = ?,
                    description = ?, cover_color = ?
                WHERE id = ?
                """,
                (
                    cleaned["title"],
                    cleaned["author"],
                    cleaned["isbn"],
                    cleaned["category"],
                    cleaned["publication_year"],
                    cleaned["page_count"],
                    cleaned["total_copies"],
                    new_available,
                    cleaned["shelf_code"],
                    cleaned["description"],
                    cleaned["cover_color"],
                    book_id,
                ),
            )
            return True, f"'{cleaned['title']}' kitabı güncellendi."

    @staticmethod
    def delete_book(book_id: int) -> tuple[bool, str]:
        """Delete a book if it has no active borrowed or pending_return records."""
        with db_transaction() as conn:
            book = conn.execute("SELECT title FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                return False, "Kitap bulunamadı."

            active = conn.execute(
                """
                SELECT COUNT(*) FROM loan_requests
                WHERE book_id = ? AND status IN ('borrowed', 'pending_return')
                """,
                (book_id,),
            ).fetchone()[0]
            if active > 0:
                return False, "Ödünç verilmiş veya iade onayı bekleyen kitap silinemez."

            conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
            return True, f"'{book['title']}' kitabı sistemden silindi."

    @staticmethod
    def _validate_book_payload(data: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
        title = str(data.get("title", "")).strip()
        author = str(data.get("author", "")).strip()
        isbn = str(data.get("isbn", "")).strip()
        category = str(data.get("category", "")).strip()
        shelf_code = str(data.get("shelf_code", "")).strip().upper()
        description = str(data.get("description", "")).strip()
        cover_color = str(data.get("cover_color", "#1e3a8a")).strip()

        if len(title) < 2:
            return False, "Kitap adı en az 2 karakter olmalıdır.", {}
        if len(author) < 2:
            return False, "Yazar adı en az 2 karakter olmalıdır.", {}
        if len(isbn) < 5:
            return False, "Geçerli bir ISBN numarası giriniz.", {}
        if len(category) < 2:
            return False, "Kategori alanı zorunludur.", {}
        if not shelf_code:
            return False, "Raf kodu (ör. A-101) zorunludur.", {}

        try:
            publication_year = int(data.get("publication_year", 2024))
            page_count = int(data.get("page_count", 200))
            total_copies = int(data.get("total_copies", 1))
        except (TypeError, ValueError):
            return False, "Yayın yılı, sayfa sayısı ve stok adedi sayısal değer olmalıdır.", {}

        if publication_year < 1000 or publication_year > 2100:
            return False, "Yayın yılı 1000 ile 2100 arasında olmalıdır.", {}
        if page_count < 1:
            return False, "Sayfa sayısı en az 1 olmalıdır.", {}
        if total_copies < 1:
            return False, "Toplam stok adedi en az 1 olmalıdır.", {}
        if not cover_color.startswith("#") or len(cover_color) not in (4, 7):
            cover_color = "#1e3a8a"

        return True, "", {
            "title": title,
            "author": author,
            "isbn": isbn,
            "category": category,
            "publication_year": publication_year,
            "page_count": page_count,
            "total_copies": total_copies,
            "shelf_code": shelf_code,
            "description": description,
            "cover_color": cover_color,
        }
