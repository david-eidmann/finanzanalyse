"""A request the server refuses with a JSON error: unknown query parameter, bad value, unknown id. The
text is German and goes to the browser as {"fehler": text}; status is the HTTP status (400, 404)."""
from .ui_error import UiError


class RequestError(UiError):
    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status = status
        self.text = text

    @classmethod
    def bad_value(cls, error: Exception) -> "RequestError":
        """a DocumentsError of a filter or sort built from the request's values (its text names the value)"""
        return cls(400, str(error))
