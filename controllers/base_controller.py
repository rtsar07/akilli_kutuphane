"""Base Controller providing request context, auth guards, CSRF protection, and flash helpers."""

import hmac
import json
import urllib.parse
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from typing import Any

import config
from core.template import render_view
from models.loan_model import LoanModel
from models.notification_model import NotificationModel
from models.user_model import UserModel

FLASH_COOKIE_NAME = "akilli_flash"


@dataclass
class Request:
    """Encapsulates incoming HTTP request data for controllers."""

    method: str
    path: str
    query: dict[str, str]
    form: dict[str, str]
    cookies: dict[str, str]
    params: dict[str, str] = field(default_factory=dict)
    user: dict[str, Any] | None = None
    flash: dict[str, str] | None = None


@dataclass
class Response:
    """Encapsulates HTTP response returned by controllers."""

    status: int = 200
    body: bytes = b""
    content_type: str = "text/html; charset=utf-8"
    headers: list[tuple[str, str]] = field(default_factory=list)


class BaseController:
    """Shared helper methods for all MVC controllers."""

    @staticmethod
    def build_request(
        method: str,
        path: str,
        query: dict[str, str],
        form: dict[str, str],
        cookie_header: str,
    ) -> Request:
        parsed = SimpleCookie()
        if cookie_header:
            parsed.load(cookie_header)
        cookies = {k: v.value for k, v in parsed.items()}

        sid = cookies.get(config.SESSION_COOKIE_NAME)
        user = UserModel.get_session_user(sid)

        flash_data = None
        raw_flash = cookies.get(FLASH_COOKIE_NAME)
        if raw_flash:
            try:
                flash_data = json.loads(urllib.parse.unquote(raw_flash))
            except Exception:
                flash_data = None

        return Request(
            method=method,
            path=path,
            query=query,
            form=form,
            cookies=cookies,
            user=user,
            flash=flash_data,
        )

    @staticmethod
    def html(
        req: Request,
        template: str,
        context: dict[str, Any] | None = None,
        status: int = 200,
        layout: str | None = "layouts/base.html",
    ) -> Response:
        ctx = dict(context or {})
        ctx.setdefault("error_message", None)
        ctx["current_user"] = req.user
        ctx["csrf_token"] = req.user.get("csrf_token", "") if req.user else ""
        ctx["flash"] = req.flash
        ctx["current_path"] = req.path
        ctx["app_name"] = config.APP_NAME

        if req.user and req.user["role"] == "admin":
            ctx["pending_counts"] = LoanModel.get_pending_counts()
        else:
            ctx["pending_counts"] = {"pending_borrow": 0, "pending_return": 0, "total_pending": 0}

        if req.user:
            ctx["unread_notifications"] = NotificationModel.count_unread(req.user["id"])
        else:
            ctx["unread_notifications"] = 0

        rendered = render_view(template, ctx, layout=layout)
        headers: list[tuple[str, str]] = []
        if req.flash is not None:
            headers.append(("Set-Cookie", f"{FLASH_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"))
        return Response(status=status, body=rendered.encode("utf-8"), headers=headers)

    @staticmethod
    def redirect(
        location: str,
        flash_message: str | None = None,
        flash_type: str = "info",
        extra_headers: list[tuple[str, str]] | None = None,
    ) -> Response:
        headers: list[tuple[str, str]] = [("Location", location)]
        if extra_headers:
            headers.extend(extra_headers)
        if flash_message:
            payload = urllib.parse.quote(json.dumps({"message": flash_message, "type": flash_type}))
            headers.append(("Set-Cookie", f"{FLASH_COOKIE_NAME}={payload}; Path=/; Max-Age=60; HttpOnly; SameSite=Lax"))
        return Response(status=303, body=b"", headers=headers)

    @staticmethod
    def require_login(req: Request) -> Response | None:
        if not req.user:
            return BaseController.redirect("/login", "Devam etmek için lütfen giriş yapın.", "warning")
        return None

    @staticmethod
    def require_admin(req: Request) -> Response | None:
        if not req.user:
            return BaseController.redirect("/login", "Yönetici paneli için giriş yapmalısınız.", "warning")
        if req.user["role"] != "admin":
            return BaseController.redirect("/", "Bu sayfaya yalnızca yöneticiler (Admin) erişebilir.", "danger")
        return None

    @staticmethod
    def verify_csrf(req: Request) -> bool:
        if not req.user:
            return False
        expected = req.user.get("csrf_token", "")
        provided = req.form.get("csrf_token", "")
        if not expected or not provided:
            return False
        return hmac.compare_digest(expected, provided)
