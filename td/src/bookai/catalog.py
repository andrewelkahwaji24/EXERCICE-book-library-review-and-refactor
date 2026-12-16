from bookai.book import Book
from bookai.errors import BookNotFoundError, DuplicateIsbnError


class Catalog:
    def __init__(self) -> None:
        self._books: list[Book] = []

    def add(self, book: Book) -> None:
        if any(b.isbn() == book.isbn() for b in self._books):
            raise DuplicateIsbnError("ISBN déjà présent au catalogue")
        self._books.append(book)

    def books(self) -> list[Book]:
        return list(self._books)

    def find(self, isbn: str) -> Book:
        for book in self._books:
            if book.isbn() == isbn:
                return book
        raise BookNotFoundError("Livre introuvable")

    def search_by_title(self, text: str) -> list[Book]:
        return [b for b in self._books if text.lower() in b.title().lower()]

    def search_by_author(self, text: str) -> list[Book]:
        return [b for b in self._books if text.lower() in b.author().lower()]
