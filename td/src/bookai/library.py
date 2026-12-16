"""Bibliothèque : coordonne le catalogue, les membres, les prêts et les e-mails."""

import datetime as dt
import random
import re
import sqlite3
import time

from bookai.book import Book, BookStatus
from bookai.catalog import Catalog
from bookai.clock import Clock
from bookai.errors import (
    BookUnavailableError,
    DuplicateMemberIdError,
    DuplicateMemberNameError,
    InvalidEmailError,
    LoanLimitReachedError,
    LoanNotFoundError,
    RenewalRefusedError,
    UnknownMemberError,
)
from bookai.fine_calculator import FineCalculator
from bookai.library_member import LibraryMember
from bookai.loan import Loan
from bookai.loan_history import LoanHistory
from bookai.loan_repository import LoanRepository
from bookai.notifier import Notifier

MAX_LOANS_PER_MEMBER = 5
LOAN_DURATION_DAYS = 21
RENEWAL_DURATION_DAYS = 21
ISBN_SERVICE_MAX_DELAY_SECONDS = 0.02
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Library:
    def __init__(
        self,
        db_path: str = ":memory:",
        *,
        clock: Clock | None = None,
        loans: LoanRepository | None = None,
    ) -> None:
        self._db = sqlite3.connect(db_path)
        self._clock = clock or Clock()
        self._catalog = Catalog()
        self._members: list[LibraryMember] = []
        self._loans = loans or LoanRepository(self._db)
        self._history = LoanHistory(self._db)
        self._fines = FineCalculator()
        self._notifier = Notifier()

    def close(self) -> None:
        self._db.close()

    # Catalogue

    def add_book(self, book: Book) -> None:
        self._catalog.add(book)

    def books(self) -> list[Book]:
        return self._catalog.books()

    def search_by_title(self, text: str) -> list[Book]:
        return self._catalog.search_by_title(text)

    def search_by_author(self, text: str) -> list[Book]:
        return self._catalog.search_by_author(text)

    def mark_lost(self, isbn: str) -> None:
        self._catalog.find(isbn).mark_lost()

    def mark_found(self, isbn: str) -> None:
        self._catalog.find(isbn).mark_found()

    def status_label(self, book: Book) -> str:
        if book.status() is BookStatus.AVAILABLE:
            return "disponible"
        if book.status() is BookStatus.LOST:
            return "perdu"
        due = self.due_date(book.isbn())
        if due is None:
            return "emprunté"
        return "emprunté jusqu'au " + due.strftime("%d/%m/%Y")

    # Membres

    def add_member(self, member: LibraryMember) -> None:
        self._members.append(member)

    def members(self) -> list[LibraryMember]:
        return list(self._members)

    def find_member(self, member_id: str) -> LibraryMember | None:
        for m in self._members:
            if m.member_id() == member_id:
                return m
        return None

    def register(self, member_id: str, name: str, email: str) -> LibraryMember:
        if not EMAIL_PATTERN.match(email):
            raise InvalidEmailError("Adresse e-mail invalide : " + email)
        if name == "":
            name = email.split("@")[0]
        if any(m.name() == name for m in self._members):
            raise DuplicateMemberNameError("Un membre s'appelle déjà " + name)
        if member_id == "":
            member_id = self._next_member_id()
        elif self.find_member(member_id) is not None:
            raise DuplicateMemberIdError("Identifiant déjà utilisé : " + member_id)
        member = LibraryMember(member_id, name, email)
        self._members.append(member)
        return member

    def _next_member_id(self) -> str:
        number = len(self._members)
        while self.find_member(f"M{number}") is not None:
            number += 1
        return f"M{number}"

    def _require_member(self, member_id: str) -> LibraryMember:
        member = self.find_member(member_id)
        if member is None:
            raise UnknownMemberError("Membre inconnu")
        return member

    def summary(self, member_id: str) -> str:
        return self._require_member(member_id).summary()

    # Prêts

    def _check_isbn_service(self) -> None:
        time.sleep(random.random() * ISBN_SERVICE_MAX_DELAY_SECONDS)

    async def checkout(
        self, member_id: str, isbn: str, days: int = LOAN_DURATION_DAYS
    ) -> dt.datetime:
        member = self._require_member(member_id)
        book = self._catalog.find(isbn)
        if not book.is_available():
            raise BookUnavailableError("Livre indisponible")
        if member.has_reached_loan_limit(MAX_LOANS_PER_MEMBER):
            raise LoanLimitReachedError(f"Limite de {MAX_LOANS_PER_MEMBER} livres atteinte")
        due = self._clock.now() + dt.timedelta(days=days)
        self._check_isbn_service()
        await self._loans.save(Loan(isbn, member_id, due))
        member.borrow_book(book)
        self._history.record("checkout", isbn, member_id, self._clock.now())
        return due

    async def return_book(self, member_id: str, isbn: str) -> None:
        member = self._require_member(member_id)
        book = self._catalog.find(isbn)
        if not member.has_borrowed(book):
            raise LoanNotFoundError("Ce membre n'a pas emprunté ce livre")
        await self._loans.delete(isbn)
        member.return_book(book)
        self._history.record("return", isbn, member_id, self._clock.now())

    async def renew(self, member_id: str, isbn: str) -> None:
        self._require_member(member_id)
        loan = self._loans.find(isbn)
        if loan is None:
            raise LoanNotFoundError("Aucun prêt en cours pour ce livre")
        if not loan.due > self._clock.now():
            raise RenewalRefusedError("Prêt en retard, renouvellement impossible")
        new_due = loan.due + dt.timedelta(days=RENEWAL_DURATION_DAYS)
        await self._loans.save(Loan(isbn, member_id, new_due))
        self._history.record("renew", isbn, member_id, self._clock.now())

    def due_date(self, isbn: str) -> dt.datetime | None:
        loan = self._loans.find(isbn)
        return None if loan is None else loan.due

    def overdue_isbns(self) -> list[str]:
        now = self._clock.now()
        return [loan.isbn for loan in self._loans.all() if loan.is_overdue(now)]

    def history(self, isbn: str) -> list[tuple[str, str, dt.datetime]]:
        return self._history.for_isbn(isbn)

    # Amendes

    def compute_fine(self, member_id: str) -> float:
        member = self._require_member(member_id)
        loans = [self._loans.find(book.isbn()) for book in member.borrowed_books()]
        return self._fines.fine_for([loan for loan in loans if loan is not None], self._clock.now())

    # E-mails

    def _find_member_and_book(self, member_id: str, isbn: str) -> tuple[LibraryMember, Book]:
        return self._require_member(member_id), self._catalog.find(isbn)

    def notify_late(self, member_id: str, isbn: str) -> None:
        self._notifier.late(*self._find_member_and_book(member_id, isbn))

    def notify_returned(self, member_id: str, isbn: str) -> None:
        self._notifier.returned(*self._find_member_and_book(member_id, isbn))

    def notify_due_soon(self, member_id: str, isbn: str) -> None:
        self._notifier.due_soon(*self._find_member_and_book(member_id, isbn))

    def sent_mails(self) -> list[str]:
        return self._notifier.sent_mails()
