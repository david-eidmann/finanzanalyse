-- 0100 (banking): figures a loan account states in the purpose of its installment bookings
-- ('Darl.-Leistung ... Für 01.10.2025 - 30.10.2025 Tilgung 1.489,84'). Derived from the purpose
-- text (rebuildable). The remaining balance ('Saldo: 127.155,39-') is not stored here but as a
-- balance_checkpoint of the file, where the reconciliation uses it.
CREATE TABLE loan_payment (
    transaction_id    INTEGER PRIMARY KEY REFERENCES bank_transaction (id),
    period_start      TEXT CHECK (period_start IS NULL OR date(period_start) IS period_start),
    period_end        TEXT CHECK (period_end IS NULL OR date(period_end) IS period_end),
    principal_cents   INTEGER CHECK (typeof(principal_cents) IN ('integer', 'null')),   -- Tilgung
    interest_cents    INTEGER CHECK (typeof(interest_cents) IN ('integer', 'null')),    -- Zinsen
    CHECK (principal_cents IS NOT NULL OR interest_cents IS NOT NULL)
);
