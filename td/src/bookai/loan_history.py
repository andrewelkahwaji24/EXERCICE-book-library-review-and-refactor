import datetime as dt
import sqlite3


class LoanHistory:
    """Journal des prêts, retours et renouvellements, stocké dans la table loan_events."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS loan_events (kind TEXT, isbn TEXT, mbr_id TEXT, at TEXT)"
        )
        self._db.commit()

    def record(self, kind: str, isbn: str, member_id: str, at: dt.datetime) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO loan_events (kind, isbn, mbr_id, at) VALUES (?, ?, ?, ?)",
                (kind, isbn, member_id, at.isoformat()),
            )

    def for_isbn(self, isbn: str) -> list[tuple[str, str, dt.datetime]]:
        rows = self._db.execute(
            "SELECT kind, mbr_id, at FROM loan_events WHERE isbn = ? ORDER BY rowid", (isbn,)
        ).fetchall()
        return [(kind, member_id, dt.datetime.fromisoformat(at)) for kind, member_id, at in rows]
