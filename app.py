"""Main MVC Application Entry Point & HTTP Server for Akıllı Kütüphane."""

import mimetypes
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config
from controllers.admin_controller import AdminController
from controllers.auth_controller import AuthController
from controllers.base_controller import BaseController
from controllers.book_controller import BookController
from controllers.loan_controller import LoanController
from core.database import init_db
from core.router import Router


def build_router() -> Router:
    """Wire all application URLs to MVC controller actions."""
    router = Router()

    # Auth routes
    router.get("/login", AuthController.login_form)
    router.post("/login", AuthController.login_submit)
    router.get("/register", AuthController.register_form)
    router.post("/register", AuthController.register_submit)
    router.post("/logout", AuthController.logout)

    # Catalog & Book routes
    router.get("/", BookController.index)
    router.get("/books/{book_id}", BookController.detail)

    # Member Loan & Notification routes
    router.get("/my-loans", LoanController.my_loans)
    router.post("/books/{book_id}/borrow", LoanController.request_borrow)
    router.post("/loans/{loan_id}/return", LoanController.request_return)
    router.post("/notifications/read", LoanController.mark_notifications_read)

    # Admin routes
    router.get("/admin", AdminController.dashboard)
    router.get("/admin/books", AdminController.books_list)
    router.get("/admin/books/new", AdminController.book_new_form)
    router.post("/admin/books/new", AdminController.book_create)
    router.get("/admin/books/{book_id}/edit", AdminController.book_edit_form)
    router.post("/admin/books/{book_id}/edit", AdminController.book_update)
    router.post("/admin/books/{book_id}/delete", AdminController.book_delete)
    router.get("/admin/requests", AdminController.requests_list)
    router.post("/admin/loans/{loan_id}/approve-borrow", AdminController.approve_borrow)
    router.post("/admin/loans/{loan_id}/reject-borrow", AdminController.reject_borrow)
    router.post("/admin/loans/{loan_id}/approve-return", AdminController.approve_return)
    router.post("/admin/loans/{loan_id}/reject-return", AdminController.reject_return)
    router.get("/admin/users", AdminController.users_list)

    return router


ROUTER = build_router()


class LibraryHTTPHandler(BaseHTTPRequestHandler):
    """Dispatches HTTP requests to static assets or MVC router controllers."""

    server_version = "AkilliKutuphaneMVC/1.0"

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def log_message(self, format: str, *args) -> None:
        # Keep console logs clean and informative
        print(f"[{self.log_date_time_string()}] {self.address_string()} - {format % args}")

    def _handle(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        clean_path = parsed.path or "/"

        if method == "GET" and clean_path.startswith("/static/"):
            self._serve_static(clean_path[len("/static/"):])
            return

        query_params = {
            k: v[-1]
            for k, v in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items()
        }

        form_data: dict[str, str] = {}
        if method == "POST":
            content_len = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(min(content_len, 1_048_576)).decode("utf-8", errors="replace")
            form_data = {
                k: v[-1]
                for k, v in urllib.parse.parse_qs(raw_body, keep_blank_values=True).items()
            }

        handler, path_params = ROUTER.resolve(method, clean_path)
        if not handler:
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"<h1>404 - Sayfa Bulunamadi</h1><p><a href='/'>Ana sayfaya don</a></p>"
            )
            return

        req = BaseController.build_request(
            method=method,
            path=clean_path,
            query=query_params,
            form=form_data,
            cookie_header=self.headers.get("Cookie", ""),
        )
        req.params = path_params

        try:
            resp = handler(req)
        except Exception as exc:
            print(f"Unhandled controller error on {method} {clean_path}: {exc}")
            self.send_response(500)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<h1>500 - Sunucu Hatasi</h1><p>Bir hata olustu.</p>")
            return

        self.send_response(resp.status)
        if resp.status not in (301, 302, 303, 307, 308):
            self.send_header("Content-Type", resp.content_type)
        for header_name, header_val in resp.headers:
            self.send_header(header_name, header_val)
        self.end_headers()
        if resp.body:
            self.wfile.write(resp.body)

    def _serve_static(self, rel_path: str) -> None:
        safe_rel = os.path.normpath(rel_path).lstrip("\\/")
        target = os.path.abspath(os.path.join(config.STATIC_DIR, safe_rel))
        static_root = os.path.abspath(config.STATIC_DIR)

        if not target.startswith(static_root) or not os.path.isfile(target):
            self.send_error(404, "Dosya bulunamadi")
            return

        ctype, _ = mimetypes.guess_type(target)
        with open(target, "rb") as fh:
            data = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run_server() -> None:
    init_db()
    server = ThreadingHTTPServer((config.HOST, config.PORT), LibraryHTTPHandler)
    print(f"Akilli Kutuphane MVC sunucusu calisiyor: http://{config.HOST}:{config.PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatiliyor...")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
