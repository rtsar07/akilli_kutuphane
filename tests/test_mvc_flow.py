"""End-to-end MVC integration tests (Router -> Controller -> Model -> View -> SQLite)."""

import os
import re
import tempfile
import unittest
from http.cookies import SimpleCookie

import config
from app import ROUTER
from controllers.base_controller import BaseController, Response
from core.database import init_db
from models.book_model import BookModel


class InProcessClient:
    """Simulates a browser client with cookies against the MVC Router & Controllers."""

    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def _cookie_header(self) -> str:
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items())

    def _capture_cookies(self, resp: Response) -> None:
        for name, value in resp.headers:
            if name.lower() == "set-cookie":
                sc = SimpleCookie()
                sc.load(value)
                for key, morsel in sc.items():
                    if morsel["max-age"] == "0" or morsel.value == "":
                        self.cookies.pop(key, None)
                    else:
                        self.cookies[key] = morsel.value

    def request(self, method: str, path: str, query: dict[str, str] | None = None, form: dict[str, str] | None = None) -> tuple[int, dict[str, str], str]:
        handler, params = ROUTER.resolve(method, path)
        assert handler is not None, f"Route not found: {method} {path}"
        req = BaseController.build_request(
            method=method,
            path=path,
            query=query or {},
            form=form or {},
            cookie_header=self._cookie_header(),
        )
        req.params = params
        resp = handler(req)
        self._capture_cookies(resp)
        headers = {k: v for k, v in resp.headers if k.lower() != "set-cookie"}
        return resp.status, headers, resp.body.decode("utf-8", errors="replace")

    def get(self, path: str, query: dict[str, str] | None = None) -> tuple[int, dict[str, str], str]:
        return self.request("GET", path, query=query)

    def post(self, path: str, form: dict[str, str] | None = None) -> tuple[int, dict[str, str], str]:
        return self.request("POST", path, form=form)


class AkilliKutuphaneMVCTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        config.DB_PATH = os.path.join(cls._tmpdir.name, "test_library.db")
        init_db(config.DB_PATH)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    @staticmethod
    def _extract_csrf(html_text: str) -> str:
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
        assert m, "CSRF token not found in HTML"
        return m.group(1)

    def test_full_admin_and_member_workflow(self) -> None:
        # 1. Public catalog renders with seeded Turkish books
        anon = InProcessClient()
        status, _, body = anon.get("/")
        self.assertEqual(status, 200)
        self.assertIn("Akıllı Kitap Kataloğu", body)
        self.assertIn("Suç ve Ceza", body)

        # 2. Register a new member
        user_client = InProcessClient()
        status, headers, _ = user_client.post(
            "/register",
            {
                "full_name": "Zeynep Kaya",
                "username": "zeynep",
                "email": "zeynep@test.local",
                "password": "secret123",
                "password_confirm": "secret123",
            },
        )
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/login")

        # 3. Member login
        status, headers, _ = user_client.post(
            "/login",
            {"identifier": "zeynep", "password": "secret123"},
        )
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/")

        # 4. Member cannot access admin routes
        status, headers, _ = user_client.get("/admin")
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/")

        # 5. Admin login and add a new book
        admin_client = InProcessClient()
        status, headers, _ = admin_client.post(
            "/login",
            {"identifier": "admin", "password": "admin123"},
        )
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/admin")

        status, _, dash_html = admin_client.get("/admin")
        self.assertEqual(status, 200)
        self.assertIn("Yönetici (Admin) Paneli", dash_html)

        status, _, form_html = admin_client.get("/admin/books/new")
        self.assertEqual(status, 200)
        admin_csrf = self._extract_csrf(form_html)

        status, headers, _ = admin_client.post(
            "/admin/books/new",
            {
                "csrf_token": admin_csrf,
                "title": "Nutuk",
                "author": "Mustafa Kemal Atatürk",
                "isbn": "978-975-16-9999-9",
                "category": "Tarih & Bilim",
                "shelf_code": "E-499",
                "total_copies": "2",
                "publication_year": "1927",
                "page_count": "650",
                "cover_color": "#991b1b",
                "description": "Cumhuriyet tarihinin temel eseri.",
            },
        )
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/admin/books")

        books = BookModel.search_books(query="978-975-16-9999-9")
        self.assertEqual(len(books), 1)
        new_book = books[0]
        self.assertEqual(new_book["available_copies"], 2)

        # 6. Member requests to borrow the new book (stock must stay 2 until admin approves)
        status, _, detail_html = user_client.get(f"/books/{new_book['id']}")
        self.assertEqual(status, 200)
        user_csrf = self._extract_csrf(detail_html)

        status, headers, _ = user_client.post(
            f"/books/{new_book['id']}/borrow",
            {"csrf_token": user_csrf, "user_note": "Araştırma için istiyorum"},
        )
        self.assertEqual(status, 303)
        self.assertEqual(BookModel.get_by_id(new_book["id"])["available_copies"], 2)

        # 7. Admin approves borrow request -> stock drops to 1
        status, _, req_html = admin_client.get("/admin/requests", query={"tab": "pending_borrow"})
        self.assertEqual(status, 200)
        self.assertIn("Nutuk", req_html)
        self.assertIn("Zeynep Kaya", req_html)

        m = re.search(r"/admin/loans/(\d+)/approve-borrow", req_html)
        self.assertIsNotNone(m)
        loan_id = int(m.group(1))

        status, _, _ = admin_client.post(
            f"/admin/loans/{loan_id}/approve-borrow",
            {"csrf_token": admin_csrf, "loan_days": "14", "admin_note": "İyi okumalar"},
        )
        self.assertEqual(status, 303)
        self.assertEqual(BookModel.get_by_id(new_book["id"])["available_copies"], 1)

        # 8. Book cannot be deleted while borrowed
        status, _, _ = admin_client.post(
            f"/admin/books/{new_book['id']}/delete",
            {"csrf_token": admin_csrf},
        )
        self.assertEqual(status, 303)
        self.assertIsNotNone(BookModel.get_by_id(new_book["id"]))

        # 9. Member sees borrowed book and submits return request (stock stays 1 until admin approves)
        status, _, my_loans_html = user_client.get("/my-loans")
        self.assertEqual(status, 200)
        self.assertIn("Nutuk", my_loans_html)
        self.assertIn("Ödünç Talebiniz Onaylandı", my_loans_html)

        status, _, _ = user_client.post(
            f"/loans/{loan_id}/return",
            {"csrf_token": user_csrf, "user_note": "Bankoya teslim ettim"},
        )
        self.assertEqual(status, 303)
        self.assertEqual(BookModel.get_by_id(new_book["id"])["available_copies"], 1)

        # 10. Admin approves return -> stock restored to 2
        status, _, _ = admin_client.post(
            f"/admin/loans/{loan_id}/approve-return",
            {"csrf_token": admin_csrf, "admin_note": "Teslim alındı"},
        )
        self.assertEqual(status, 303)
        self.assertEqual(BookModel.get_by_id(new_book["id"])["available_copies"], 2)

        # 11. Member sees completion & notification
        status, _, my_loans_after = user_client.get("/my-loans")
        self.assertEqual(status, 200)
        self.assertIn("İade Edildi", my_loans_after)
        self.assertIn("İade Talebiniz Onaylandı", my_loans_after)

        # 12. Admin users page renders
        status, _, users_html = admin_client.get("/admin/users")
        self.assertEqual(status, 200)
        self.assertIn("Zeynep Kaya", users_html)

    def test_reject_flows_edit_delete_and_search(self) -> None:
        admin_client = InProcessClient()
        admin_client.post("/login", {"identifier": "admin", "password": "admin123"})
        _, _, dash = admin_client.get("/admin/books/new")
        admin_csrf = self._extract_csrf(dash)

        # Create book with 1 copy
        admin_client.post(
            "/admin/books/new",
            {
                "csrf_token": admin_csrf,
                "title": "Kuyucaklı Yusuf",
                "author": "Sabahattin Ali",
                "isbn": "978-975-363-999-8",
                "category": "Türk Edebiyatı",
                "shelf_code": "B-299",
                "total_copies": "1",
                "publication_year": "1937",
                "page_count": "220",
                "cover_color": "#0f766e",
                "description": "Anadolu kasaba yaşamını anlatan klasik roman.",
            },
        )
        book = BookModel.search_books(query="978-975-363-999-8")[0]

        # Edit book
        status, _, edit_html = admin_client.get(f"/admin/books/{book['id']}/edit")
        self.assertEqual(status, 200)
        self.assertIn("Kuyucaklı Yusuf", edit_html)
        admin_client.post(
            f"/admin/books/{book['id']}/edit",
            {
                "csrf_token": admin_csrf,
                "title": "Kuyucaklı Yusuf (Özel Baskı)",
                "author": "Sabahattin Ali",
                "isbn": "978-975-363-999-8",
                "category": "Türk Edebiyatı",
                "shelf_code": "B-299",
                "total_copies": "1",
                "publication_year": "1937",
                "page_count": "224",
                "cover_color": "#0f766e",
                "description": "Güncellenmiş açıklama.",
            },
        )
        self.assertEqual(BookModel.get_by_id(book["id"])["title"], "Kuyucaklı Yusuf (Özel Baskı)")

        # Member (ayse) logs in and searches
        ayse = InProcessClient()
        ayse.post("/login", {"identifier": "ayse", "password": "123456"})
        status, _, search_html = ayse.get("/", query={"q": "Kuyucaklı", "available": "1"})
        self.assertEqual(status, 200)
        self.assertIn("Kuyucaklı Yusuf (Özel Baskı)", search_html)

        _, _, det = ayse.get(f"/books/{book['id']}")
        ayse_csrf = self._extract_csrf(det)

        # Borrow request -> admin rejects
        ayse.post(f"/books/{book['id']}/borrow", {"csrf_token": ayse_csrf, "user_note": "İlk deneme"})
        _, _, req_html = admin_client.get("/admin/requests", query={"tab": "pending_borrow"})
        m = re.search(rf"/admin/loans/(\d+)/reject-borrow", req_html)
        self.assertIsNotNone(m)
        rej_loan_id = int(m.group(1))
        admin_client.post(
            f"/admin/loans/{rej_loan_id}/reject-borrow",
            {"csrf_token": admin_csrf, "admin_note": "Bakım nedeniyle bekletildi"},
        )
        self.assertEqual(BookModel.get_by_id(book["id"])["available_copies"], 1)

        # Borrow again -> approve -> return request -> reject return -> reverts to borrowed
        ayse.post(f"/books/{book['id']}/borrow", {"csrf_token": ayse_csrf, "user_note": "İkinci deneme"})
        _, _, req_html2 = admin_client.get("/admin/requests", query={"tab": "pending_borrow"})
        m2 = re.search(rf"/admin/loans/(\d+)/approve-borrow", req_html2)
        self.assertIsNotNone(m2)
        loan_id2 = int(m2.group(1))
        admin_client.post(f"/admin/loans/{loan_id2}/approve-borrow", {"csrf_token": admin_csrf, "loan_days": "7"})
        self.assertEqual(BookModel.get_by_id(book["id"])["available_copies"], 0)

        ayse.post(f"/loans/{loan_id2}/return", {"csrf_token": ayse_csrf, "user_note": "İade ettim"})
        admin_client.post(
            f"/admin/loans/{loan_id2}/reject-return",
            {"csrf_token": admin_csrf, "admin_note": "Kitap henüz bankoya ulaşmadı"},
        )
        # Stock must still be 0 because return was rejected
        self.assertEqual(BookModel.get_by_id(book["id"])["available_copies"], 0)

        # Mark notifications read & logout
        status, headers, _ = ayse.post("/notifications/read", {"csrf_token": ayse_csrf})
        self.assertEqual(status, 303)
        status, headers, _ = ayse.post("/logout", {"csrf_token": ayse_csrf})
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/login")


if __name__ == "__main__":
    unittest.main(verbosity=2)
