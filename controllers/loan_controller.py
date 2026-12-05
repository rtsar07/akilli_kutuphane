"""Member Loan Controller (Borrow Requests, Return Requests, Notifications)."""

from controllers.base_controller import BaseController, Request, Response
from models.loan_model import LoanModel
from models.notification_model import NotificationModel


class LoanController(BaseController):
    """Handles member borrow/return actions requiring admin approval."""

    @staticmethod
    def my_loans(req: Request) -> Response:
        guard = LoanController.require_login(req)
        if guard:
            return guard

        loans = LoanModel.get_user_loans(req.user["id"])
        notifications = NotificationModel.get_for_user(req.user["id"], limit=10)

        active_loans = [l for l in loans if l["status"] in ("borrowed", "pending_return")]
        pending_borrows = [l for l in loans if l["status"] == "pending_borrow"]
        history_loans = [l for l in loans if l["status"] in ("returned", "rejected")]

        return LoanController.html(
            req,
            "loans/my_loans.html",
            {
                "page_title": "Kitaplarım & Taleplerim",
                "active_loans": active_loans,
                "pending_borrows": pending_borrows,
                "history_loans": history_loans,
                "notifications": notifications,
            },
        )

    @staticmethod
    def request_borrow(req: Request) -> Response:
        guard = LoanController.require_login(req)
        if guard:
            return guard
        if not LoanController.verify_csrf(req):
            return LoanController.redirect("/", "Güvenlik doğrulaması başarısız.", "danger")

        try:
            book_id = int(req.params.get("book_id", "0"))
        except ValueError:
            return LoanController.redirect("/", "Geçersiz kitap kimliği.", "danger")

        user_note = req.form.get("user_note", "")
        ok, msg = LoanModel.request_borrow(req.user["id"], book_id, user_note)
        return LoanController.redirect(
            f"/books/{book_id}",
            flash_message=msg,
            flash_type="success" if ok else "danger",
        )

    @staticmethod
    def request_return(req: Request) -> Response:
        guard = LoanController.require_login(req)
        if guard:
            return guard
        if not LoanController.verify_csrf(req):
            return LoanController.redirect("/my-loans", "Güvenlik doğrulaması başarısız.", "danger")

        try:
            loan_id = int(req.params.get("loan_id", "0"))
        except ValueError:
            return LoanController.redirect("/my-loans", "Geçersiz kayıt kimliği.", "danger")

        user_note = req.form.get("user_note", "")
        ok, msg = LoanModel.request_return(loan_id, req.user["id"], user_note)
        return LoanController.redirect(
            "/my-loans",
            flash_message=msg,
            flash_type="success" if ok else "danger",
        )

    @staticmethod
    def mark_notifications_read(req: Request) -> Response:
        guard = LoanController.require_login(req)
        if guard:
            return guard
        if not LoanController.verify_csrf(req):
            return LoanController.redirect("/my-loans", "Güvenlik doğrulaması başarısız.", "danger")

        NotificationModel.mark_all_read(req.user["id"])
        return LoanController.redirect("/my-loans", "Tüm bildirimler okundu olarak işaretlendi.", "info")
