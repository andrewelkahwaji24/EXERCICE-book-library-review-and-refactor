import datetime as dt
import sqlite3

from bookai.loan import Loan


class LoanRepository:
    """Prêts en cours, stockés dans la table loans."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS loans (isbn TEXT PRIMARY KEY, mbr_id TEXT, due TEXT)"
        )
        self._db.commit()

    async def save(self, loan: Loan) -> None:
        # Le bloc with valide la transaction, ou l'annule si l'écriture lève.
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO loans (isbn, mbr_id, due) VALUES (?, ?, ?)",
                (loan.isbn, loan.member_id, loan.due.isoformat()),
            )

    async def delete(self, isbn: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM loans WHERE isbn = ?", (isbn,))

    def find(self, isbn: str) -> Loan | None:
        row = self._db.execute(
            "SELECT isbn, mbr_id, due FROM loans WHERE isbn = ?", (isbn,)
        ).fetchone()
        if row is None:
            return None
        return Loan(row[0], row[1], dt.datetime.fromisoformat(row[2]))

    def all(self) -> list[Loan]:
        rows = self._db.execute("SELECT isbn, mbr_id, due FROM loans ORDER BY isbn").fetchall()
        return [
            Loan(isbn, member_id, dt.datetime.fromisoformat(due)) for isbn, member_id, due in rows
        ]
