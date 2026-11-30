-- contracts: what akte.toml says about the term that 0001 cannot hold, and dated notes (e.g. a
-- special cancellation right after a premium increase).
-- contract / contract_note are index tables (rebuilt by 'finanz akten sync' from akten/).

-- last day of the first term (inclusive); later terms follow from renewal_kind/renewal_months
ALTER TABLE contract ADD COLUMN first_term_end TEXT
    CHECK (first_term_end IS NULL OR date(first_term_end) IS first_term_end);
-- 'verlaengerung' = renews by renewal_months, 'unbefristet' = after the first term cancellable at
-- any time with the notice period, 'keine' = ends after the first term; NULL = unknown
ALTER TABLE contract ADD COLUMN renewal_kind TEXT
    CHECK (renewal_kind IS NULL OR renewal_kind IN ('verlaengerung', 'unbefristet', 'keine'));
ALTER TABLE contract ADD COLUMN renewal_months INTEGER
    CHECK (renewal_months IS NULL OR renewal_months > 0);
-- notice periods given in days or weeks (weeks * 7); months stay in notice_period_months
ALTER TABLE contract ADD COLUMN notice_period_days INTEGER
    CHECK (notice_period_days IS NULL OR notice_period_days >= 0);

CREATE TABLE contract_note (
    id             INTEGER PRIMARY KEY,
    akte_key       TEXT NOT NULL REFERENCES contract (akte_key) ON DELETE CASCADE ON UPDATE CASCADE,
    note_date      TEXT NOT NULL CHECK (date(note_date) IS note_date),
    kind           TEXT NOT NULL CHECK (kind IN ('sonderkuendigung', 'frist', 'hinweis')),
    text           TEXT NOT NULL CHECK (text <> ''),
    document_path  TEXT                                   -- evidence, as document.path
);
CREATE INDEX ix_contract_note_akte ON contract_note (akte_key, note_date);
