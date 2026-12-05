"""Book Catalog & Smart Recommendation Controller."""

from controllers.base_controller import BaseController, Request, Response
from models.book_model import BookModel
from models.loan_model import LoanModel


class BookController(BaseController):
    """Handles public/member catalog browsing, smart search, and book details."""

    @staticmethod
    def index(req: Request) -> Response:
        query = req.query.get("q", "")
        category = req.query.get("category", "")
        only_available = req.query.get("available", "") == "1"
        sort = req.query.get("sort", "newest")

        books = BookModel.search_books(
            query=query,
            category=category,
            only_available=only_available,
            sort=sort,
        )
        categories = BookModel.get_categories()
        user_id = req.user["id"] if req.user else None
        recommendations = BookModel.get_smart_recommendations(user_id=user_id, limit=4)

        user_book_statuses: dict[int, str] = {}
        if req.user:
            for loan in LoanModel.get_user_loans(req.user["id"]):
                if loan["status"] in ("pending_borrow", "borrowed", "pending_return"):
                    user_book_statuses[loan["book_id"]] = loan["status"]

        return BookController.html(
            req,
            "books/index.html",
            {
                "page_title": "Akıllı Kitap Kataloğu",
                "books": books,
                "categories": categories,
                "recommendations": recommendations,
                "user_book_statuses": user_book_statuses,
                "filters": {
                    "q": query,
                    "category": category,
                    "available": only_available,
                    "sort": sort,
                },
            },
        )

    @staticmethod
    def detail(req: Request) -> Response:
        try:
            book_id = int(req.params.get("book_id", "0"))
        except ValueError:
            return BookController.redirect("/", "Geçersiz kitap kimliği.", "danger")

        book = BookModel.get_by_id(book_id)
        if not book:
            return BookController.redirect("/", "Aradığınız kitap bulunamadı.", "warning")

        active_loan = None
        if req.user:
            active_loan = LoanModel.get_user_book_active_loan(req.user["id"], book_id)

        similar_books = BookModel.get_smart_recommendations(
            user_id=req.user["id"] if req.user else None,
            exclude_book_id=book_id,
            preferred_category=book["category"],
            limit=3,
        )

        return BookController.html(
            req,
            "books/detail.html",
            {
                "page_title": book["title"],
                "book": book,
                "active_loan": active_loan,
                "similar_books": similar_books,
            },
        )
