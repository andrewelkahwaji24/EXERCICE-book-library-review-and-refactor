from enum import Enum


class BookStatus(Enum):
    AVAILABLE = "available"
    BORROWED = "borrowed"
    LOST = "lost"


ALLOWED_TRANSITIONS: dict[BookStatus, frozenset[BookStatus]] = {
    BookStatus.AVAILABLE: frozenset({BookStatus.BORROWED, BookStatus.LOST}),
    BookStatus.BORROWED: frozenset({BookStatus.AVAILABLE, BookStatus.LOST}),
    BookStatus.LOST: frozenset({BookStatus.AVAILABLE}),
}


class InvalidStatusTransitionError(Exception):
    pass


class Book:
    def __init__(self, title: str, author: str, year: int, isbn: str) -> None:
        self._title = title
        self._author = author
        self._isbn = isbn
        self._year = year
        self._status = BookStatus.AVAILABLE

    def title(self) -> str:
        return self._title

    def author(self) -> str:
        return self._author

    def year(self) -> int:
        return self._year

    def isbn(self) -> str:
        return self._isbn

    def status(self) -> BookStatus:
        return self._status

    def is_available(self) -> bool:
        return self._status is BookStatus.AVAILABLE

    def borrow(self) -> None:
        self._move_to(BookStatus.BORROWED)

    def return_book(self) -> None:
        if self._status is not BookStatus.BORROWED:
            raise InvalidStatusTransitionError("Ce livre n'est pas emprunté")
        self._move_to(BookStatus.AVAILABLE)

    def mark_lost(self) -> None:
        self._move_to(BookStatus.LOST)

    def mark_found(self) -> None:
        if self._status is not BookStatus.LOST:
            raise InvalidStatusTransitionError("Ce livre n'est pas perdu")
        self._move_to(BookStatus.AVAILABLE)

    def _move_to(self, new_status: BookStatus) -> None:
        if new_status not in ALLOWED_TRANSITIONS[self._status]:
            raise InvalidStatusTransitionError(
                f"Passage impossible de {self._status.value} à {new_status.value}"
            )
        self._status = new_status
