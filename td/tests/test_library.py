import asyncio
import datetime as dt
import sqlite3
from pathlib import Path

import pytest

from bookai.book import Book
from bookai.clock import Clock
from bookai.errors import (
    BookUnavailableError,
    DuplicateIsbnError,
    DuplicateMemberIdError,
    DuplicateMemberNameError,
    InvalidEmailError,
    LoanLimitReachedError,
    LoanNotFoundError,
    RenewalRefusedError,
    UnknownMemberError,
)
from bookai.library import Library
from bookai.library_member import LibraryMember
from bookai.loan import Loan
from bookai.loan_repository import LoanRepository
from bookai.notifier import MAX_STORED_NOTIFICATIONS


class FixedClock(Clock):
    def __init__(self, current: dt.datetime) -> None:
        self.current = current

    def now(self) -> dt.datetime:
        return self.current


@pytest.fixture
def lib() -> Library:
    library = Library()
    library.add_book(Book("Dune", "Frank Herbert", 1965, "111"))
    library.add_book(Book("Emma", "Jane Austen", 1815, "222"))
    library.add_member(LibraryMember("m1", "Alice", "alice@example.org"))
    return library


def test_search_by_title(lib: Library) -> None:
    assert [b.isbn() for b in lib.search_by_title("dun")] == ["111"]


def test_search_by_author(lib: Library) -> None:
    assert [b.isbn() for b in lib.search_by_author("austen")] == ["222"]


def test_duplicate_isbn_is_rejected(lib: Library) -> None:
    with pytest.raises(DuplicateIsbnError):
        lib.add_book(Book("Autre", "X", 2000, "111"))


def test_checkout_marks_book_borrowed(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    assert lib.status_label(lib.books()[0]).startswith("emprunté jusqu'au")


def test_checkout_unavailable_book(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    with pytest.raises(BookUnavailableError):
        asyncio.run(lib.checkout("m1", "111"))


def test_checkout_limit_is_five(lib: Library) -> None:
    for i in range(5):
        lib.add_book(Book(f"T{i}", "A", 2000, f"9{i}"))
        asyncio.run(lib.checkout("m1", f"9{i}"))
    with pytest.raises(LoanLimitReachedError):
        asyncio.run(lib.checkout("m1", "111"))


def test_checkout_unknown_member(lib: Library) -> None:
    with pytest.raises(UnknownMemberError):
        asyncio.run(lib.checkout("zzz", "111"))


def test_return_makes_book_available(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    asyncio.run(lib.return_book("m1", "111"))
    assert lib.status_label(lib.books()[0]) == "disponible"
    assert lib.due_date("111") is None


def test_fine_for_overdue_loan(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111", days=-4))
    assert lib.compute_fine("m1") == pytest.approx(2.0)
    assert lib.overdue_isbns() == ["111"]


def test_no_fine_when_on_time(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    assert lib.compute_fine("m1") == 0.0


def test_renew_extends_due_date(lib: Library) -> None:
    first = asyncio.run(lib.checkout("m1", "111"))
    asyncio.run(lib.renew("m1", "111"))
    assert lib.due_date("111") == first + dt.timedelta(days=21)


def test_lost_label(lib: Library) -> None:
    lib.mark_lost("222")
    assert lib.status_label(lib.books()[1]) == "perdu"


def test_notify_late_builds_mail(lib: Library) -> None:
    lib.notify_late("m1", "111")
    assert lib.sent_mails() == [
        "bibliotheque@example.org|alice@example.org|Retard : Dune"
        "|Bonjour Alice, « Dune » est en retard."
    ]


def test_register_derives_name_from_email(lib: Library) -> None:
    assert lib.register("m2", "", "bob@example.org").name() == "bob"


def test_register_rejects_bad_email(lib: Library) -> None:
    with pytest.raises(InvalidEmailError):
        lib.register("m2", "Bob", "bob.example.org")


def test_register_rejects_duplicate_name(lib: Library) -> None:
    lib.register("m2", "Bob", "bob@example.org")
    with pytest.raises(DuplicateMemberNameError):
        lib.register("m3", "Bob", "bob2@example.org")


def test_register_rejects_duplicate_derived_name(lib: Library) -> None:
    lib.register("m2", "", "bob@example.org")
    with pytest.raises(DuplicateMemberNameError):
        lib.register("m3", "", "bob@example.net")


def test_register_generates_unused_id(lib: Library) -> None:
    lib.register("M2", "Bob", "bob@example.org")
    member = lib.register("", "Carol", "carol@example.org")
    assert member.member_id() == "M3"


def test_register_rejects_duplicate_id(lib: Library) -> None:
    with pytest.raises(DuplicateMemberIdError):
        lib.register("m1", "Bob", "bob@example.org")


def test_renew_unknown_member(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    with pytest.raises(UnknownMemberError):
        asyncio.run(lib.renew("zzz", "111"))


def test_renew_without_loan(lib: Library) -> None:
    with pytest.raises(LoanNotFoundError):
        asyncio.run(lib.renew("m1", "111"))


def test_renew_overdue_loan_is_refused(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111", days=-1))
    with pytest.raises(RenewalRefusedError):
        asyncio.run(lib.renew("m1", "111"))


def test_summary(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    assert lib.summary("m1") == "Alice : 1 livre(s), premier : Dune"


def test_summary_without_loan(lib: Library) -> None:
    assert lib.summary("m1") == "Alice : 0 livre(s), premier : aucun"


def test_borrowed_books_cannot_be_changed_from_outside(lib: Library) -> None:
    asyncio.run(lib.checkout("m1", "111"))
    member = lib.find_member("m1")
    assert member is not None
    member.borrowed_books().clear()
    assert member.borrowed_count() == 1


def test_due_date_is_read_from_database(tmp_path: Path) -> None:
    db_path = str(tmp_path / "loans.db")
    first = Library(db_path)
    first.add_book(Book("Dune", "Frank Herbert", 1965, "111"))
    first.add_member(LibraryMember("m1", "Alice", "alice@example.org"))
    due = asyncio.run(first.checkout("m1", "111"))
    first.close()
    reopened = Library(db_path)
    assert reopened.due_date("111") == due
    reopened.close()


def test_due_date_is_21_days_from_now(lib: Library) -> None:
    expected = dt.datetime.now() + dt.timedelta(days=21)
    due = asyncio.run(lib.checkout("m1", "111"))
    assert due - expected < dt.timedelta(milliseconds=10)


@pytest.mark.parametrize("notify", ["notify_late", "notify_returned", "notify_due_soon"])
def test_notify_unknown_member(lib: Library, notify: str) -> None:
    with pytest.raises(UnknownMemberError):
        getattr(lib, notify)("zzz", "111")


def test_mark_lost_then_found(lib: Library) -> None:
    lib.mark_lost("111")
    assert lib.status_label(lib.books()[0]) == "perdu"
    lib.mark_found("111")
    assert lib.status_label(lib.books()[0]) == "disponible"


class FailingLoanRepository(LoanRepository):
    """Dépôt qui accepte les lectures mais refuse les écritures choisies."""

    def __init__(self) -> None:
        super().__init__(sqlite3.connect(":memory:"))
        self.fail_on_save = False
        self.fail_on_delete = False

    async def save(self, loan: Loan) -> None:
        if self.fail_on_save:
            raise sqlite3.OperationalError("base indisponible")
        await super().save(loan)

    async def delete(self, isbn: str) -> None:
        if self.fail_on_delete:
            raise sqlite3.OperationalError("base indisponible")
        await super().delete(isbn)


def _library_with(loans: LoanRepository) -> Library:
    library = Library(loans=loans)
    library.add_book(Book("Dune", "Frank Herbert", 1965, "111"))
    library.add_member(LibraryMember("m1", "Alice", "alice@example.org"))
    return library


def test_failed_checkout_leaves_memory_unchanged() -> None:
    loans = FailingLoanRepository()
    loans.fail_on_save = True
    library = _library_with(loans)
    with pytest.raises(sqlite3.OperationalError):
        asyncio.run(library.checkout("m1", "111"))
    member = library.find_member("m1")
    assert member is not None
    assert member.borrowed_count() == 0
    assert library.books()[0].is_available()


def test_failed_return_keeps_the_loan() -> None:
    loans = FailingLoanRepository()
    library = _library_with(loans)
    asyncio.run(library.checkout("m1", "111"))
    loans.fail_on_delete = True
    with pytest.raises(sqlite3.OperationalError):
        asyncio.run(library.return_book("m1", "111"))
    assert not library.books()[0].is_available()
    assert library.due_date("111") is not None


def test_fine_uses_the_injected_clock() -> None:
    start = dt.datetime(2026, 1, 1, 12, 0)
    clock = FixedClock(start)
    library = Library(clock=clock)
    library.add_book(Book("Dune", "Frank Herbert", 1965, "111"))
    library.add_member(LibraryMember("m1", "Alice", "alice@example.org"))
    due = asyncio.run(library.checkout("m1", "111"))
    assert due == start + dt.timedelta(days=21)
    clock.current = due + dt.timedelta(days=4)
    assert library.compute_fine("m1") == pytest.approx(2.0)


def test_return_of_a_book_not_borrowed_by_member(lib: Library) -> None:
    with pytest.raises(LoanNotFoundError):
        asyncio.run(lib.return_book("m1", "111"))


def test_history_is_kept_in_database(tmp_path: Path) -> None:
    db_path = str(tmp_path / "loans.db")
    first = Library(db_path)
    first.add_book(Book("Dune", "Frank Herbert", 1965, "111"))
    first.add_member(LibraryMember("m1", "Alice", "alice@example.org"))
    asyncio.run(first.checkout("m1", "111"))
    asyncio.run(first.return_book("m1", "111"))
    first.close()
    reopened = Library(db_path)
    assert [(kind, member) for kind, member, _ in reopened.history("111")] == [
        ("checkout", "m1"),
        ("return", "m1"),
    ]
    reopened.close()


def test_stored_notifications_are_capped(lib: Library) -> None:
    for _ in range(MAX_STORED_NOTIFICATIONS + 10):
        lib.notify_late("m1", "111")
    assert len(lib.sent_mails()) == MAX_STORED_NOTIFICATIONS
