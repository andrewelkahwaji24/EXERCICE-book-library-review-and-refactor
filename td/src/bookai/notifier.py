"""Rédaction et envoi des e-mails adressés aux membres."""

from collections import deque

from bookai.book import Book
from bookai.library_member import LibraryMember

LIBRARY_SENDER = "bibliotheque@example.org"
DUE_SOON_DAYS = 3
MAX_STORED_NOTIFICATIONS = 100


class Notifier:
    def __init__(self, sender: str = LIBRARY_SENDER) -> None:
        self._sender = sender
        self._sent: deque[str] = deque(maxlen=MAX_STORED_NOTIFICATIONS)

    def late(self, member: LibraryMember, book: Book) -> None:
        self._send(
            member,
            f"Retard : {book.title()}",
            f"Bonjour {member.name()}, « {book.title()} » est en retard.",
        )

    def returned(self, member: LibraryMember, book: Book) -> None:
        self._send(
            member,
            f"Retour : {book.title()}",
            f"Bonjour {member.name()}, nous avons bien reçu « {book.title()} ».",
        )

    def due_soon(self, member: LibraryMember, book: Book) -> None:
        self._send(
            member,
            f"Bientôt dû : {book.title()}",
            f"Bonjour {member.name()}, « {book.title()} » est à rendre sous {DUE_SOON_DAYS} jours.",
        )

    def sent_mails(self) -> list[str]:
        return list(self._sent)

    def _send(self, member: LibraryMember, subject: str, body: str) -> None:
        self._sent.append(f"{self._sender}|{member.email()}|{subject}|{body}")
