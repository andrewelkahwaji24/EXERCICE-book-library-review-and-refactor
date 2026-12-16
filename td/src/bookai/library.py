"""Bibliothèque : catalogue, prêts, amendes, e-mails et historique."""

import datetime as dt
import random
import re
import sqlite3
import time
from collections import deque

from bookai.book import Book, BookStatus
from bookai.library_member import LibraryMember

MAX_LOANS_PER_MEMBER = 5
LOAN_DURATION_DAYS = 21
RENEWAL_DURATION_DAYS = 21
DUE_SOON_DAYS = 3
LATE_FEE_RATE = 0.5
LATE_FEE_CURRENCY = "EUR"
ISBN_SERVICE_MAX_DELAY_SECONDS = 0.02
MAX_STORED_NOTIFICATIONS = 100
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LibraryError(Exception):
    """Base commune des erreurs de règles métier de la bibliothèque."""


class DuplicateIsbnError(LibraryError):
    pass


class BookNotFoundError(LibraryError):
    pass


class InvalidMemberError(LibraryError):
    pass


class InvalidEmailError(InvalidMemberError):
    pass


class DuplicateMemberNameError(InvalidMemberError):
    pass


class DuplicateMemberIdError(InvalidMemberError):
    pass


class UnknownMemberError(LibraryError):
    pass


class LoanNotFoundError(LibraryError):
    pass


class RenewalRefusedError(LibraryError):
    pass


class BookUnavailableError(LibraryError):
    pass


class LoanLimitReachedError(LibraryError):
    pass


class LateFee:
    def __init__(self, rate: float, currency: str) -> None:
        self.rate = rate
        self.currency = currency

    def amount(self, days: int) -> float:
        return days * self.rate


class Library:
    def __init__(self, db_path: str = ":memory:") -> None:
        self._books: list[Book] = []
        self._members: list[LibraryMember] = []
        self._notifications: deque[str] = deque(maxlen=MAX_STORED_NOTIFICATIONS)
        self._fee = LateFee(LATE_FEE_RATE, LATE_FEE_CURRENCY)
        self._db = sqlite3.connect(db_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS loans (isbn TEXT PRIMARY KEY, mbr_id TEXT, due TEXT)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS loan_events (kind TEXT, isbn TEXT, mbr_id TEXT, at TEXT)"
        )
        self._db.commit()

    def add_book(self, book: Book) -> None:
        for b in self._books:
            if b.isbn() == book.isbn():
                raise DuplicateIsbnError("ISBN déjà présent au catalogue")
        self._books.append(book)

    def books(self) -> list[Book]:
        return self._books

    def search_by_title(self, text: str) -> list[Book]:
        results: list[Book] = []
        for b in self._books:
            if text.lower() in b.title().lower():
                results.append(b)
        return results

    def search_by_author(self, text: str) -> list[Book]:
        results: list[Book] = []
        for b in self._books:
            if text.lower() in b.author().lower():
                results.append(b)
        return results

    def _find_book(self, isbn: str) -> Book:
        for b in self._books:
            if b.isbn() == isbn:
                return b
        raise BookNotFoundError("Livre introuvable")

    def status_label(self, book: Book) -> str:
        if book.status() is BookStatus.AVAILABLE:
            return "disponible"
        if book.status() is BookStatus.LOST:
            return "perdu"
        if book.status() is BookStatus.BORROWED:
            due = self.due_date(book.isbn())
            if due is not None:
                return "emprunté jusqu'au " + due.strftime("%d/%m/%Y")
            return "emprunté"
        return "inconnu"

    def mark_lost(self, isbn: str) -> None:
        book = self._find_book(isbn)
        book.mark_lost()

    def mark_found(self, isbn: str) -> None:
        book = self._find_book(isbn)
        book.mark_found()

    def add_member(self, member: LibraryMember) -> None:
        self._members.append(member)

    def members(self) -> list[LibraryMember]:
        return self._members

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

    def summary(self, member_id: str) -> str:
        member = self.find_member(member_id)
        if member is None:
            raise UnknownMemberError("Membre inconnu")
        return member.summary()

    def _check_isbn_service(self) -> None:
        time.sleep(random.random() * ISBN_SERVICE_MAX_DELAY_SECONDS)

    async def checkout(
        self, member_id: str, isbn: str, days: int = LOAN_DURATION_DAYS
    ) -> dt.datetime:
        member = self.find_member(member_id)
        if member is None:
            raise UnknownMemberError("Membre inconnu")
        book = self._find_book(isbn)
        if not book.is_available():
            raise BookUnavailableError("Livre indisponible")
        if member.has_reached_loan_limit(MAX_LOANS_PER_MEMBER):
            raise LoanLimitReachedError(
                "Limite de " + str(MAX_LOANS_PER_MEMBER) + " livres atteinte"
            )
        due = dt.datetime.now() + dt.timedelta(days=days)
        self._check_isbn_service()
        await self._persist_loan(isbn, member_id, due)
        member.borrow_book(book)
        self._record_event("checkout", isbn, member_id)
        return due

    async def return_book(self, member_id: str, isbn: str) -> None:
        member = self.find_member(member_id)
        if member is None:
            raise UnknownMemberError("Membre inconnu")
        book = self._find_book(isbn)
        if not member.has_borrowed(book):
            raise LoanNotFoundError("Ce membre n'a pas emprunté ce livre")
        await self._persist_return(isbn)
        member.return_book(book)
        self._record_event("return", isbn, member_id)

    async def renew(self, member_id: str, isbn: str) -> None:
        if self.find_member(member_id) is None:
            raise UnknownMemberError("Membre inconnu")
        due = self.due_date(isbn)
        if due is None:
            raise LoanNotFoundError("Aucun prêt en cours pour ce livre")
        if due <= dt.datetime.now():
            raise RenewalRefusedError("Prêt en retard, renouvellement impossible")
        new_due = due + dt.timedelta(days=RENEWAL_DURATION_DAYS)
        await self._persist_loan(isbn, member_id, new_due)
        self._record_event("renew", isbn, member_id)

    def _record_event(self, kind: str, isbn: str, member_id: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO loan_events (kind, isbn, mbr_id, at) VALUES (?, ?, ?, ?)",
                (kind, isbn, member_id, dt.datetime.now().isoformat()),
            )

    def history(self, isbn: str) -> list[tuple[str, str, dt.datetime]]:
        rows = self._db.execute(
            "SELECT kind, mbr_id, at FROM loan_events WHERE isbn = ? ORDER BY rowid", (isbn,)
        ).fetchall()
        return [(kind, member_id, dt.datetime.fromisoformat(at)) for kind, member_id, at in rows]

    def due_date(self, isbn: str) -> dt.datetime | None:
        row = self._db.execute("SELECT due FROM loans WHERE isbn = ?", (isbn,)).fetchone()
        if row is None:
            return None
        return dt.datetime.fromisoformat(row[0])

    def overdue_isbns(self) -> list[str]:
        now = dt.datetime.now()
        rows = self._db.execute("SELECT isbn, due FROM loans ORDER BY isbn").fetchall()
        return [isbn for isbn, due in rows if dt.datetime.fromisoformat(due) < now]

    async def _persist_loan(self, isbn: str, member_id: str, due: dt.datetime) -> None:
        # Le bloc with valide la transaction, ou l'annule si l'écriture lève.
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO loans (isbn, mbr_id, due) VALUES (?, ?, ?)",
                (isbn, member_id, due.isoformat()),
            )

    async def _persist_return(self, isbn: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM loans WHERE isbn = ?", (isbn,))

    def close(self) -> None:
        self._db.close()

    def compute_fine(self, member_id: str) -> float:
        member = self.find_member(member_id)
        if member is None:
            raise UnknownMemberError("Membre inconnu")
        total = 0.0
        for book in member.borrowed_books():
            due = self.due_date(book.isbn())
            if due is not None and due < dt.datetime.now():
                late_days = (dt.datetime.now() - due).days
                total = total + self._fee.amount(max(late_days, 0))
        return total

    def _find_member_and_book(self, member_id: str, isbn: str) -> tuple[LibraryMember, Book]:
        member = self.find_member(member_id)
        if member is None:
            raise UnknownMemberError("Membre inconnu")
        return member, self._find_book(isbn)

    def _notify(self, member: LibraryMember, subject: str, body: str) -> None:
        self._notifications.append(
            "bibliotheque@example.org|" + member.email() + "|" + subject + "|" + body
        )

    def notify_late(self, member_id: str, isbn: str) -> None:
        member, book = self._find_member_and_book(member_id, isbn)
        subject = "Retard : " + book.title()
        body = "Bonjour " + member.name() + ", « " + book.title() + " » est en retard."
        self._notify(member, subject, body)

    def notify_returned(self, member_id: str, isbn: str) -> None:
        member, book = self._find_member_and_book(member_id, isbn)
        subject = "Retour : " + book.title()
        body = "Bonjour " + member.name() + ", nous avons bien reçu « " + book.title() + " »."
        self._notify(member, subject, body)

    def notify_due_soon(self, member_id: str, isbn: str) -> None:
        member, book = self._find_member_and_book(member_id, isbn)
        subject = "Bientôt dû : " + book.title()
        body = (
            "Bonjour "
            + member.name()
            + ", « "
            + book.title()
            + " » est à rendre sous "
            + str(DUE_SOON_DAYS)
            + " jours."
        )
        self._notify(member, subject, body)

    def sent_mails(self) -> list[str]:
        return list(self._notifications)
