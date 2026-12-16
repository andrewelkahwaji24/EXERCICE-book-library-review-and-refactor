import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Loan:
    isbn: str
    member_id: str
    due: dt.datetime

    def is_overdue(self, now: dt.datetime) -> bool:
        return self.due < now
