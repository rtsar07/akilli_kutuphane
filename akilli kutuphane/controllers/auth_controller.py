"""Authentication Controller (Login, Register, Logout)."""

import config
from controllers.base_controller import BaseController, Request, Response
from models.user_model import UserModel


class AuthController(BaseController):
    """Handles user/admin authentication and member registration."""

    @staticmethod
    def login_form(req: Request) -> Response:
        if req.user:
            target = "/admin" if req.user["role"] == "admin" else "/"
            return AuthController.redirect(target)
        return AuthController.html(
            req,
            "auth/login.html",
            {"page_title": "Giriş Yap", "identifier": ""},
        )

    @staticmethod
    def login_submit(req: Request) -> Response:
        identifier = req.form.get("identifier", "").strip()
        password = req.form.get("password", "")

        user = UserModel.authenticate(identifier, password)
        if not user:
            return AuthController.html(
                req,
                "auth/login.html",
                {
                    "page_title": "Giriş Yap",
                    "identifier": identifier,
                    "error_message": "Kullanıcı adı/e-posta veya şifre hatalı.",
                },
                status=401,
            )

        sid, _ = UserModel.create_session(user["id"])
        cookie_val = (
            f"{config.SESSION_COOKIE_NAME}={sid}; Path=/; "
            f"Max-Age={config.SESSION_DURATION_HOURS * 3600}; HttpOnly; SameSite=Lax"
        )
        target = "/admin" if user["role"] == "admin" else "/"
        return AuthController.redirect(
            target,
            flash_message=f"Hoş geldiniz, {user['full_name']}!",
            flash_type="success",
            extra_headers=[("Set-Cookie", cookie_val)],
        )

    @staticmethod
    def register_form(req: Request) -> Response:
        if req.user:
            return AuthController.redirect("/")
        return AuthController.html(
            req,
            "auth/register.html",
            {
                "page_title": "Kayıt Ol",
                "form_data": {"full_name": "", "username": "", "email": ""},
            },
        )

    @staticmethod
    def register_submit(req: Request) -> Response:
        full_name = req.form.get("full_name", "")
        username = req.form.get("username", "")
        email = req.form.get("email", "")
        password = req.form.get("password", "")
        password_confirm = req.form.get("password_confirm", "")

        if password != password_confirm:
            return AuthController.html(
                req,
                "auth/register.html",
                {
                    "page_title": "Kayıt Ol",
                    "form_data": {"full_name": full_name, "username": username, "email": email},
                    "error_message": "Girilen şifreler birbiriyle eşleşmiyor.",
                },
                status=400,
            )

        ok, msg, _ = UserModel.register(full_name, username, email, password)
        if not ok:
            return AuthController.html(
                req,
                "auth/register.html",
                {
                    "page_title": "Kayıt Ol",
                    "form_data": {"full_name": full_name, "username": username, "email": email},
                    "error_message": msg,
                },
                status=400,
            )

        return AuthController.redirect("/login", flash_message=msg, flash_type="success")

    @staticmethod
    def logout(req: Request) -> Response:
        if req.user and not AuthController.verify_csrf(req):
            return AuthController.redirect("/", "Güvenlik doğrulaması başarısız.", "danger")
        sid = req.cookies.get(config.SESSION_COOKIE_NAME)
        UserModel.delete_session(sid)
        clear_cookie = f"{config.SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"
        return AuthController.redirect(
            "/login",
            flash_message="Başarıyla çıkış yaptınız.",
            flash_type="info",
            extra_headers=[("Set-Cookie", clear_cookie)],
        )
