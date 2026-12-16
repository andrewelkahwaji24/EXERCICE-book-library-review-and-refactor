import datetime as dt

from bookai.loan import Loan

LATE_FEE_RATE = 0.5
LATE_FEE_CURRENCY = "EUR"


class FineCalculator:
    def __init__(self, rate: float = LATE_FEE_RATE, currency: str = LATE_FEE_CURRENCY) -> None:
        self.rate = rate
        self.currency = currency

    def amount(self, days: int) -> float:
        return days * self.rate

    def fine_for(self, loans: list[Loan], now: dt.datetime) -> float:
        late_days = (max((now - loan.due).days, 0) for loan in loans if loan.is_overdue(now))
        return sum(self.amount(days) for days in late_days)
