import pytest

from bookai.book import Book, BookStatus, InvalidStatusTransitionError


def test_new_book_is_available() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    assert book.is_available()


def test_borrow_then_return() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    book.borrow()
    assert not book.is_available()
    book.return_book()
    assert book.is_available()


def test_lost_book_cannot_be_borrowed() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    book.mark_lost()
    with pytest.raises(InvalidStatusTransitionError):
        book.borrow()


def test_available_book_cannot_be_returned() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    with pytest.raises(InvalidStatusTransitionError):
        book.return_book()


def test_borrowed_book_cannot_be_found() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    book.borrow()
    with pytest.raises(InvalidStatusTransitionError):
        book.mark_found()


def test_lost_then_found_is_available() -> None:
    book = Book("Dune", "Frank Herbert", 1965, "111")
    book.mark_lost()
    book.mark_found()
    assert book.status() is BookStatus.AVAILABLE
