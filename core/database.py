"""SQLite database initialization, security helpers, and Turkish seed data."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

import config


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt$hash string."""
    if "$" not in stored_hash:
        return False
    salt, expected_hex = stored_hash.split("$", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys and Row factory."""
    conn = sqlite3.connect(db_path or config.DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_transaction(db_path: str | None = None):
    """Context manager that commits on success and rolls back on exception."""
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    """Create tables if missing and insert initial demo data on first run."""
    target_path = db_path or config.DB_PATH
    conn = get_connection(target_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')) DEFAULT 'user',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                csrf_token TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                isbn TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL,
                publication_year INTEGER NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 200,
                total_copies INTEGER NOT NULL CHECK (total_copies >= 1),
                available_copies INTEGER NOT NULL CHECK (available_copies >= 0),
                shelf_code TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                cover_color TEXT NOT NULL DEFAULT '#1e40af',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS loan_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                book_id INTEGER NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN ('pending_borrow', 'borrowed', 'pending_return', 'returned', 'rejected')
                ),
                requested_at TEXT NOT NULL,
                approved_at TEXT,
                due_date TEXT,
                return_requested_at TEXT,
                returned_at TEXT,
                user_note TEXT NOT NULL DEFAULT '',
                admin_note TEXT NOT NULL DEFAULT '',
                processed_by INTEGER,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
                FOREIGN KEY (processed_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                level TEXT NOT NULL DEFAULT 'info',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
        seed_initial_data(conn)
    finally:
        conn.close()


def seed_initial_data(conn: sqlite3.Connection) -> None:
    """Populate realistic Turkish library data if database is empty."""
    user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count > 0:
        return

    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    users = [
        ("Sistem Yöneticisi", "admin", "admin@kutuphane.local", hash_password("admin123"), "admin", now_str),
        ("Ayşe Yılmaz", "ayse", "ayse@kutuphane.local", hash_password("123456"), "user", now_str),
        ("Mehmet Demir", "mehmet", "mehmet@kutuphane.local", hash_password("123456"), "user", now_str),
    ]
    conn.executemany(
        """
        INSERT INTO users (full_name, username, email, password_hash, role, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    books = [
        (
            "Suç ve Ceza",
            "Fyodor Dostoyevski",
            "978-975-458-902-1",
            "Dünya Klasikleri",
            1866,
            687,
            4,
            3,
            "A-101",
            "Raskolnikov'un vicdan, ahlak ve adaletle yüzleşmesini konu alan psikolojik başyapıt.",
            "#1e3a8a",
            now_str,
        ),
        (
            "Kürk Mantolu Madonna",
            "Sabahattin Ali",
            "978-975-363-802-9",
            "Türk Edebiyatı",
            1943,
            160,
            5,
            4,
            "B-204",
            "Raif Efendi'nin Berlin yıllarında Maria Puder'e duyduğu unutulmaz aşkın hikayesi.",
            "#7c2d12",
            now_str,
        ),
        (
            "1984",
            "George Orwell",
            "978-975-071-853-3",
            "Distopya & Bilim Kurgu",
            1949,
            352,
            3,
            2,
            "C-305",
            "Büyük Birader'in gözetimi altındaki totaliter toplumda özgür düşünce mücadelesi.",
            "#991b1b",
            now_str,
        ),
        (
            "Clean Code (Temiz Kod)",
            "Robert C. Martin",
            "978-013-235-088-4",
            "Yazılım & Teknoloji",
            2008,
            464,
            3,
            3,
            "D-112",
            "Okunabilir, sürdürülebilir ve kaliteli yazılım geliştirme prensipleri rehberi.",
            "#0f766e",
            now_str,
        ),
        (
            "Sapiens: İnsan Türünün Kısa Bir Tarihi",
            "Yuval Noah Harari",
            "978-605-472-907-4",
            "Tarih & Bilim",
            2011,
            412,
            4,
            4,
            "E-401",
            "Bilişsel devrimden modern çağa insanlığın evrimsel ve kültürel yolculuğu.",
            "#b45309",
            now_str,
        ),
        (
            "Tutunamayanlar",
            "Oğuz Atay",
            "978-975-470-011-4",
            "Türk Edebiyatı",
            1972,
            724,
            2,
            2,
            "B-208",
            "Modern Türk edebiyatının dönüm noktası sayılan derinlikli ve ironik başyapıt.",
            "#4338ca",
            now_str,
        ),
        (
            "Dune",
            "Frank Herbert",
            "978-605-375-479-4",
            "Distopya & Bilim Kurgu",
            1965,
            712,
            3,
            3,
            "C-310",
            "Arrakis çöl gezegeninde güç, ekoloji ve kader üzerine epik bilim kurgu romanı.",
            "#92400e",
            now_str,
        ),
        (
            "Algoritmalara Giriş",
            "Thomas H. Cormen",
            "978-026-204-630-5",
            "Yazılım & Teknoloji",
            2022,
            1312,
            2,
            1,
            "D-118",
            "Veri yapıları, grafik algoritmaları ve karmaşıklık analizi için kapsamlı başvuru kaynağı.",
            "#0369a1",
            now_str,
        ),
        (
            "Şeker Portakalı",
            "José Mauro de Vasconcelos",
            "978-975-073-860-9",
            "Dünya Klasikleri",
            1968,
            182,
            4,
            4,
            "A-109",
            "Küçük Zeze'nin hayal gücü ve yaşamın sert gerçekleriyle tanışmasını anlatan dokunaklı roman.",
            "#c2410c",
            now_str,
        ),
        (
            "Atomik Alışkanlıklar",
            "James Clear",
            "978-605-299-838-0",
            "Kişisel Gelişim",
            2018,
            352,
            3,
            3,
            "F-502",
            "Küçük günlük iyileştirmelerin uzun vadede olağanüstü sonuçlar doğurma bilimi.",
            "#15803d",
            now_str,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO books (
            title, author, isbn, category, publication_year, page_count,
            total_copies, available_copies, shelf_code, description, cover_color, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        books,
    )

    # Seed realistic workflow examples so both admin and user immediately see live states:
    # 1) Ayşe has an active borrowed book ("Suç ve Ceza")
    # 2) Ayşe has a pending borrow request ("1984")
    # 3) Mehmet has a pending return request ("Kürk Mantolu Madonna")
    # 4) Mehmet has an active borrowed book that is overdue ("Algoritmalara Giriş")
    admin_id = conn.execute("SELECT id FROM users WHERE username='admin'").fetchone()["id"]
    ayse_id = conn.execute("SELECT id FROM users WHERE username='ayse'").fetchone()["id"]
    mehmet_id = conn.execute("SELECT id FROM users WHERE username='mehmet'").fetchone()["id"]

    b1 = conn.execute("SELECT id FROM books WHERE isbn='978-975-458-902-1'").fetchone()["id"]
    b2 = conn.execute("SELECT id FROM books WHERE isbn='978-975-363-802-9'").fetchone()["id"]
    b3 = conn.execute("SELECT id FROM books WHERE isbn='978-975-071-853-3'").fetchone()["id"]
    b8 = conn.execute("SELECT id FROM books WHERE isbn='978-026-204-630-5'").fetchone()["id"]

    # Adjust available copies to match active loans:
    # b1 borrowed by Ayşe (-1 -> 3) -> already seeded 3
    # b2 pending_return by Mehmet (-1 -> 4) -> already seeded 4
    # b3 pending_borrow by Ayşe (not decremented until admin approves! Wait: let's keep b3 at 3 if not approved yet)
    conn.execute("UPDATE books SET available_copies = 3 WHERE id = ?", (b3,))

    loans = [
        (
            ayse_id,
            b1,
            "borrowed",
            (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
            (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
            (now + timedelta(days=9)).strftime("%Y-%m-%d"),
            None,
            None,
            "Dönem ödevim için ödünç almak istiyorum.",
            "Onaylandı, keyifli okumalar.",
            admin_id,
        ),
        (
            ayse_id,
            b3,
            "pending_borrow",
            (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S"),
            None,
            None,
            None,
            None,
            "Hafta sonu okumak için talep ediyorum.",
            "",
            None,
        ),
        (
            mehmet_id,
            b2,
            "pending_return",
            (now - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S"),
            (now - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S"),
            (now + timedelta(days=4)).strftime("%Y-%m-%d"),
            (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S"),
            None,
            "Roman okuma kulübü için.",
            "Onaylandı.",
            admin_id,
        ),
        (
            mehmet_id,
            b8,
            "borrowed",
            (now - timedelta(days=18)).strftime("%Y-%m-%d %H:%M:%S"),
            (now - timedelta(days=18)).strftime("%Y-%m-%d %H:%M:%S"),
            (now - timedelta(days=4)).strftime("%Y-%m-%d"),
            None,
            None,
            "Algoritma sınavına hazırlık.",
            "14 gün süreyle onaylandı.",
            admin_id,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO loan_requests (
            user_id, book_id, status, requested_at, approved_at, due_date,
            return_requested_at, returned_at, user_note, admin_note, processed_by
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        loans,
    )

    notifications = [
        (
            ayse_id,
            "Ödünç Talebiniz Onaylandı",
            "'Suç ve Ceza' kitabı için ödünç alma talebiniz yönetici tarafından onaylandı.",
            "success",
            0,
            (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        ),
        (
            mehmet_id,
            "Teslim Tarihi Geçti",
            "'Algoritmalara Giriş' kitabının son teslim tarihi 4 gün geçmiştir. Lütfen iade talebi oluşturun.",
            "warning",
            0,
            now_str,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO notifications (user_id, title, message, level, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        notifications,
    )
    conn.commit()
