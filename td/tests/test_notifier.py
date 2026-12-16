from bookai.book import Book
from bookai.library_member import LibraryMember
from bookai.notifier import Notifier


def test_returned_mail() -> None:
    notifier = Notifier()
    notifier.returned(
        LibraryMember("m1", "Alice", "alice@example.org"),
        Book("Dune", "Frank Herbert", 1965, "111"),
    )
    assert notifier.sent_mails() == [
        "bibliotheque@example.org|alice@example.org|Retour : Dune"
        "|Bonjour Alice, nous avons bien reçu « Dune »."
    ]


def test_sender_can_be_changed() -> None:
    notifier = Notifier(sender="accueil@example.org")
    notifier.due_soon(
        LibraryMember("m1", "Alice", "alice@example.org"),
        Book("Dune", "Frank Herbert", 1965, "111"),
    )
    assert notifier.sent_mails()[0].startswith("accueil@example.org|alice@example.org|")
