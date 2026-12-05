"""Lightweight MVC HTTP router with path parameter extraction."""

import re
from typing import Callable


class Router:
    """Maps (HTTP method, URL pattern) pairs to controller callables."""

    def __init__(self) -> None:
        self._routes: list[tuple[str, re.Pattern[str], Callable]] = []

    def add(self, method: str, pattern: str, handler: Callable) -> None:
        """Register a route like '/books/{book_id}' for a given HTTP method."""
        regex_str = re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", r"(?P<\1>[^/]+)", pattern)
        compiled = re.compile(f"^{regex_str}$")
        self._routes.append((method.upper(), compiled, handler))

    def get(self, pattern: str, handler: Callable) -> None:
        self.add("GET", pattern, handler)

    def post(self, pattern: str, handler: Callable) -> None:
        self.add("POST", pattern, handler)

    def resolve(self, method: str, path: str) -> tuple[Callable | None, dict[str, str]]:
        """Return matching (handler, params) or (None, {}) if no route matches."""
        method_upper = method.upper()
        for route_method, compiled, handler in self._routes:
            if route_method != method_upper:
                continue
            match = compiled.match(path)
            if match:
                return handler, match.groupdict()
        return None, {}
