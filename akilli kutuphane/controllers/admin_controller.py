"""Admin Controller for book management, loan/return approvals, and analytics."""

import config
from controllers.base_controller import BaseController, Request, Response
from models.book_model import BookModel
from models.loan_model import LoanModel
from models.user_model import UserModel


class AdminController(BaseController):
    """Handles all administrator operations."""

    @staticmethod
    def dashboard(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard

        stats = LoanModel.get_dashboard_stats()
        pending_borrows = LoanModel.get_admin_loans("pending_borrow")
        pending_returns = LoanModel.get_admin_loans("pending_return")
        active_loans = LoanModel.get_admin_loans("borrowed")
        overdue_loans = [l for l in active_loans if l["is_overdue"]]

        return AdminController.html(
            req,
            "admin/dashboard.html",
            {
                "page_title": "Yönetici Paneli",
                "stats": stats,
                "pending_borrows": pending_borrows[:5],
                "pending_returns": pending_returns[:5],
                "overdue_loans": overdue_loans[:5],
            },
        )

    @staticmethod
    def books_list(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard

        q = req.query.get("q", "")
        books = BookModel.search_books(query=q, sort="newest")
        return AdminController.html(
            req,
            "admin/books.html",
            {
                "page_title": "Kitap Yönetimi",
                "books": books,
                "query": q,
            },
        )

    @staticmethod
    def book_new_form(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard

        return AdminController.html(
            req,
            "admin/book_form.html",
            {
                "page_title": "Yeni Kitap Ekle",
                "is_edit": False,
                "action_url": "/admin/books/new",
                "palette": BookModel.COVER_PALETTE,
                "book": {
                    "title": "",
                    "author": "",
                    "isbn": "",
                    "category": "",
                    "publication_year": 2024,
                    "page_count": 240,
                    "total_copies": 3,
                    "shelf_code": "",
                    "description": "",
                    "cover_color": BookModel.COVER_PALETTE[0],
                },
            },
        )

    @staticmethod
    def book_create(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/books", "Güvenlik doğrulaması başarısız.", "danger")

        ok, msg, _ = BookModel.create_book(req.form)
        if not ok:
            return AdminController.html(
                req,
                "admin/book_form.html",
                {
                    "page_title": "Yeni Kitap Ekle",
                    "is_edit": False,
                    "action_url": "/admin/books/new",
                    "palette": BookModel.COVER_PALETTE,
                    "book": req.form,
                    "error_message": msg,
                },
                status=400,
            )

        return AdminController.redirect("/admin/books", msg, "success")

    @staticmethod
    def book_edit_form(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard

        try:
            book_id = int(req.params.get("book_id", "0"))
        except ValueError:
            return AdminController.redirect("/admin/books", "Geçersiz kitap kimliği.", "danger")

        book = BookModel.get_by_id(book_id)
        if not book:
            return AdminController.redirect("/admin/books", "Kitap bulunamadı.", "warning")

        return AdminController.html(
            req,
            "admin/book_form.html",
            {
                "page_title": f"Kitap Düzenle: {book['title']}",
                "is_edit": True,
                "action_url": f"/admin/books/{book_id}/edit",
                "palette": BookModel.COVER_PALETTE,
                "book": book,
            },
        )

    @staticmethod
    def book_update(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/books", "Güvenlik doğrulaması başarısız.", "danger")

        try:
            book_id = int(req.params.get("book_id", "0"))
        except ValueError:
            return AdminController.redirect("/admin/books", "Geçersiz kitap kimliği.", "danger")

        ok, msg = BookModel.update_book(book_id, req.form)
        if not ok:
            book_form = dict(req.form)
            book_form["id"] = book_id
            return AdminController.html(
                req,
                "admin/book_form.html",
                {
                    "page_title": "Kitap Düzenle",
                    "is_edit": True,
                    "action_url": f"/admin/books/{book_id}/edit",
                    "palette": BookModel.COVER_PALETTE,
                    "book": book_form,
                    "error_message": msg,
                },
                status=400,
            )

        return AdminController.redirect("/admin/books", msg, "success")

    @staticmethod
    def book_delete(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/books", "Güvenlik doğrulaması başarısız.", "danger")

        try:
            book_id = int(req.params.get("book_id", "0"))
        except ValueError:
            return AdminController.redirect("/admin/books", "Geçersiz kitap kimliği.", "danger")

        ok, msg = BookModel.delete_book(book_id)
        return AdminController.redirect("/admin/books", msg, "success" if ok else "danger")

    @staticmethod
    def requests_list(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard

        tab = req.query.get("tab", "all")
        valid_tabs = {"all", "pending_borrow", "pending_return", "borrowed", "returned", "rejected"}
        if tab not in valid_tabs:
            tab = "all"

        loans = LoanModel.get_admin_loans(None if tab == "all" else tab)
        counts = LoanModel.get_pending_counts()
        return AdminController.html(
            req,
            "admin/requests.html",
            {
                "page_title": "Ödünç & İade Onayları",
                "loans": loans,
                "active_tab": tab,
                "counts": counts,
                "default_days": config.DEFAULT_LOAN_DAYS,
            },
        )

    @staticmethod
    def approve_borrow(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/requests", "Güvenlik doğrulaması başarısız.", "danger")

        loan_id = int(req.params.get("loan_id", "0"))
        try:
            loan_days = int(req.form.get("loan_days", config.DEFAULT_LOAN_DAYS))
        except ValueError:
            loan_days = config.DEFAULT_LOAN_DAYS
        admin_note = req.form.get("admin_note", "")

        ok, msg = LoanModel.approve_borrow(loan_id, req.user["id"], loan_days, admin_note)
        return AdminController.redirect(
            req.form.get("next", "/admin/requests"),
            msg,
            "success" if ok else "danger",
        )

    @staticmethod
    def reject_borrow(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/requests", "Güvenlik doğrulaması başarısız.", "danger")

        loan_id = int(req.params.get("loan_id", "0"))
        admin_note = req.form.get("admin_note", "")
        ok, msg = LoanModel.reject_borrow(loan_id, req.user["id"], admin_note)
        return AdminController.redirect(
            req.form.get("next", "/admin/requests"),
            msg,
            "info" if ok else "danger",
        )

    @staticmethod
    def approve_return(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/requests", "Güvenlik doğrulaması başarısız.", "danger")

        loan_id = int(req.params.get("loan_id", "0"))
        admin_note = req.form.get("admin_note", "")
        ok, msg = LoanModel.approve_return(loan_id, req.user["id"], admin_note)
        return AdminController.redirect(
            req.form.get("next", "/admin/requests"),
            msg,
            "success" if ok else "danger",
        )

    @staticmethod
    def reject_return(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard
        if not AdminController.verify_csrf(req):
            return AdminController.redirect("/admin/requests", "Güvenlik doğrulaması başarısız.", "danger")

        loan_id = int(req.params.get("loan_id", "0"))
        admin_note = req.form.get("admin_note", "")
        ok, msg = LoanModel.reject_return(loan_id, req.user["id"], admin_note)
        return AdminController.redirect(
            req.form.get("next", "/admin/requests"),
            msg,
            "warning" if ok else "danger",
        )

    @staticmethod
    def users_list(req: Request) -> Response:
        guard = AdminController.require_admin(req)
        if guard:
            return guard

        users = UserModel.list_users_with_stats()
        return AdminController.html(
            req,
            "admin/users.html",
            {
                "page_title": "Üye Yönetimi",
                "users": users,
            },
        )
