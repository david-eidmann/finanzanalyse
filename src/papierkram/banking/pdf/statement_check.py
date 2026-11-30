"""The hard check of one statement: opening balance + sum of the parsed bookings = closing
balance, to the cent. A statement that does not add up is refused - a missing or misread
booking must never reach the database."""
from __future__ import annotations

from ...core.money import Money
from .statement import Statement
from .statement_error import StatementError


class StatementCheck:
    def verify(self, statement: Statement, file_name: str) -> None:
        booked = statement.booked_cents()
        expected = statement.closing.cents - statement.opening.cents
        if booked != expected:
            raise StatementError(
                f"{file_name} ({statement.label}): Anfangssaldo {Money.format(statement.opening.cents)} + "
                f"{len(statement.bookings)} Buchungen {Money.format(booked)} ergibt "
                f"{Money.format(statement.opening.cents + booked)}, der Auszug nennt als Endsaldo "
                f"{Money.format(statement.closing.cents)} (Differenz {Money.format(booked - expected)}) - "
                "nicht importiert")
        if statement.closing.balance_date < statement.opening.balance_date:
            raise StatementError(f"{file_name} ({statement.label}): Endsaldo vom {statement.closing.balance_date} liegt "
                                 f"vor dem Anfangssaldo vom {statement.opening.balance_date} - nicht importiert")
