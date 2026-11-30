-- 0101 (banking): (1) loan_payment for every instalment, with the way each figure was obtained;
-- (2) booking_acknowledgement, the applied form of Gunnar's decisions on reported bookings.
-- Additive for readers: loan_payment keeps its name and columns (rebuilt only to add table CHECKs),
-- existing rows were read from the purpose text and are marked 'text'. 'finanz booking derive'
-- recomputes the table for all instalments (docs/banking.md, "Darlehen").

CREATE TABLE loan_payment_0101 (
    transaction_id          INTEGER PRIMARY KEY REFERENCES bank_transaction (id),
    period_start            TEXT CHECK (period_start IS NULL OR date(period_start) IS period_start),
    period_end              TEXT CHECK (period_end IS NULL OR date(period_end) IS period_end),
    principal_cents         INTEGER CHECK (typeof(principal_cents) IN ('integer', 'null')),   -- Tilgung
    interest_cents          INTEGER CHECK (typeof(interest_cents) IN ('integer', 'null')),    -- Zinsen
    -- how the figure was obtained: 'text' = stated in the purpose of the instalment,
    -- 'interest_booking' = the interest debit of the same day (interest_transaction_id),
    -- 'difference' = instalment minus the other figure
    principal_source        TEXT CHECK (principal_source IN ('text', 'difference')),
    interest_source         TEXT CHECK (interest_source IN ('text', 'interest_booking', 'difference')),
    interest_transaction_id INTEGER REFERENCES bank_transaction (id),
    CHECK (principal_cents IS NOT NULL OR interest_cents IS NOT NULL),
    CHECK ((principal_cents IS NULL) = (principal_source IS NULL)),
    CHECK ((interest_cents IS NULL) = (interest_source IS NULL)),
    CHECK ((interest_transaction_id IS NOT NULL) = (ifnull(interest_source, '') = 'interest_booking'))
);
INSERT INTO loan_payment_0101 (transaction_id, period_start, period_end, principal_cents, interest_cents,
                               principal_source, interest_source)
    SELECT transaction_id, period_start, period_end, principal_cents, interest_cents,
           CASE WHEN principal_cents IS NOT NULL THEN 'text' END,
           CASE WHEN interest_cents IS NOT NULL THEN 'text' END
    FROM loan_payment;
DROP TABLE loan_payment;
ALTER TABLE loan_payment_0101 RENAME TO loan_payment;
CREATE INDEX ix_loan_payment_interest ON loan_payment (interest_transaction_id)
    WHERE interest_transaction_id IS NOT NULL;

-- Applied decisions of 'finanz booking confirm' (an index table: the decisions themselves live in
-- state.toml, keyed on file rows, and are re-applied after every import and by 'finanz booking derive').
--   real:     the booking is real although the export import_file_id does not list it
--   distinct: the two bookings are different payments (no merge candidate, no open case)
CREATE TABLE booking_acknowledgement (
    id                    INTEGER PRIMARY KEY,
    kind                  TEXT NOT NULL CHECK (kind IN ('real', 'distinct')),
    transaction_id        INTEGER NOT NULL REFERENCES bank_transaction (id),
    other_transaction_id  INTEGER REFERENCES bank_transaction (id),
    import_file_id        INTEGER REFERENCES import_file (id),
    CHECK ((kind = 'real') = (import_file_id IS NOT NULL AND other_transaction_id IS NULL)),
    CHECK ((kind = 'distinct') = (other_transaction_id IS NOT NULL AND import_file_id IS NULL)),
    CHECK (other_transaction_id IS NULL OR other_transaction_id > transaction_id)
);
CREATE UNIQUE INDEX ux_booking_acknowledgement ON booking_acknowledgement
    (kind, transaction_id, ifnull(other_transaction_id, 0), ifnull(import_file_id, 0));
CREATE INDEX ix_booking_acknowledgement_other ON booking_acknowledgement (other_transaction_id)
    WHERE other_transaction_id IS NOT NULL;
