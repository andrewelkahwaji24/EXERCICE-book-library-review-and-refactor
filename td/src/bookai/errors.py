"""Erreurs des règles métier de la bibliothèque."""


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
