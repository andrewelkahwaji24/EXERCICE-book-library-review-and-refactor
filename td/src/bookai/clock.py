import datetime as dt


class Clock:
    """Donne l'heure courante. Les tests peuvent la remplacer par une heure fixe."""

    def now(self) -> dt.datetime:
        return dt.datetime.now()
