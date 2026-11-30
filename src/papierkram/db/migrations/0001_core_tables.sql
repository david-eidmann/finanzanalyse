-- 0001: core tables (docs/data_model.md describes every column in German).
-- Conventions: money as integer cents (*_cents, typeof() checked: a column of type INTEGER would
-- store 12.5 or 'abc' as they are), dates as ISO text YYYY-MM-DD (checked with date(x) IS x),
-- timestamps as ISO text in UTC (YYYY-MM-DDTHH:MM:SSZ), booleans as 0/1.
-- Truth tables: account, import_file, bank_transaction, transaction_source, balance_checkpoint,
-- category, category_rule, transaction_category, document_link, contract_transaction.
-- Index tables (rebuilt from akten/ by 'finanz akten sync', may be emptied at any time):
-- contract, contract_payee, contract_premium, document. Nothing in a truth table references an
-- index row by its id; links use stable keys (akte_key, document path + sha256).
-- Bookings are never deleted by an importer; everything Gunnar assigned by hand references a
-- booking without ON DELETE, so deleting a booking with manual work attached fails loudly.

-- ===== banking ==================================================================================

CREATE TABLE account (
    id               INTEGER PRIMARY KEY,
    bank             TEXT NOT NULL,                       -- 'Sparkasse', 'Consorsbank'
    account_number   TEXT NOT NULL,                       -- bank's number without leading zeros
    iban             TEXT UNIQUE,                         -- upper case, no spaces; NULL if unknown
    bic              TEXT,
    kind             TEXT NOT NULL CHECK (kind IN ('giro', 'loan', 'clearing', 'savings',
                                                   'depot', 'credit_card', 'other')),
    name             TEXT NOT NULL,                       -- Gunnar's label, e.g. 'Girokonto'
    owner            TEXT,
    currency         TEXT NOT NULL DEFAULT 'EUR' CHECK (length(currency) = 3),
    storage_key      TEXT NOT NULL UNIQUE,                -- folder below daten/bank, '<bank>/<konto>'
    opened_on        TEXT CHECK (opened_on IS NULL OR date(opened_on) IS opened_on),
    closed_on        TEXT CHECK (closed_on IS NULL OR date(closed_on) IS closed_on),
    note             TEXT,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (bank, account_number),
    CHECK (iban IS NULL OR (iban = upper(iban) AND instr(iban, ' ') = 0))
);

-- Every IBAN an account has been known by (a bank merger changes the IBAN, the account number
-- stays; old transfers keep naming the old IBAN). account.iban is the current one.
CREATE TABLE account_iban (
    iban             TEXT PRIMARY KEY CHECK (iban = upper(iban) AND instr(iban, ' ') = 0 AND length(iban) >= 15),
    account_id       INTEGER NOT NULL REFERENCES account (id),
    first_seen       TEXT CHECK (first_seen IS NULL OR date(first_seen) IS first_seen),  -- booking dates
    last_seen        TEXT CHECK (last_seen IS NULL OR date(last_seen) IS last_seen),     -- of the files naming it
    CHECK (first_seen IS NULL OR last_seen IS NULL OR first_seen <= last_seen)
);
CREATE INDEX ix_account_iban_account ON account_iban (account_id);

CREATE TABLE import_file (
    id               INTEGER PRIMARY KEY,
    sha256           TEXT NOT NULL UNIQUE CHECK (length(sha256) = 64),
    account_id       INTEGER NOT NULL REFERENCES account (id),
    format           TEXT NOT NULL,                       -- importer id, e.g. 'sparkasse_camt_csv'
    original_name    TEXT NOT NULL,                       -- file name as delivered
    stored_path      TEXT NOT NULL UNIQUE,                -- relative to the data dir, '/'-separated
    size_bytes       INTEGER NOT NULL CHECK (size_bytes >= 0),
    period_start     TEXT CHECK (period_start IS NULL OR date(period_start) IS period_start),
    period_end       TEXT CHECK (period_end IS NULL OR date(period_end) IS period_end),
    row_count        INTEGER NOT NULL CHECK (row_count >= 0),       -- final bookings in the file
    inserted_count   INTEGER NOT NULL DEFAULT 0 CHECK (inserted_count >= 0),
    skipped_pending  INTEGER NOT NULL DEFAULT 0 CHECK (skipped_pending >= 0),
    -- 'debits_only': the export was filtered (only Belastungen), its period is not complete
    content_filter   TEXT NOT NULL DEFAULT 'none' CHECK (content_filter IN ('none', 'debits_only', 'credits_only')),
    exported_at      TEXT,                                -- export time stated in the file, if any
    statement_year   INTEGER CHECK (statement_year IS NULL OR statement_year BETWEEN 1900 AND 2999),
    statement_no     INTEGER CHECK (statement_no IS NULL OR statement_no >= 1),  -- 'Auszug 7/2020'
    imported_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (period_start IS NULL OR period_end IS NULL OR period_start <= period_end),
    CHECK ((statement_year IS NULL) = (statement_no IS NULL))
);
CREATE INDEX ix_import_file_account ON import_file (account_id, period_start);
CREATE INDEX ix_import_file_statement ON import_file (account_id, statement_year, statement_no)
    WHERE statement_no IS NOT NULL;

-- One row per real booking. Its fields come from the best source (CSV over PDF); every file row
-- that delivered or confirmed it is in transaction_source. dedup_key is the booking's slot
-- 'v1:<booking_date>:<amount_cents>:<n>' (n = 1, 2, ... among the bookings of the account with
-- this day and amount, in a canonical order of their content and file rows - independent of the
-- import order; a later import may renumber a group, so references are by id, never by this key);
-- the matching rule is described in docs/banking.md.
CREATE TABLE bank_transaction (
    id                    INTEGER PRIMARY KEY,
    account_id            INTEGER NOT NULL REFERENCES account (id),
    booking_date          TEXT NOT NULL CHECK (date(booking_date) IS booking_date),
    value_date            TEXT CHECK (value_date IS NULL OR date(value_date) IS value_date),
    value_date_raw        TEXT,                           -- delivered value date that is no date ('30.02.26')
    amount_cents          INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer'),  -- negative = debit
    currency              TEXT NOT NULL DEFAULT 'EUR' CHECK (length(currency) = 3),
    booking_text          TEXT NOT NULL DEFAULT '',       -- Buchungstext, e.g. 'FOLGELASTSCHRIFT'
    purpose               TEXT NOT NULL DEFAULT '',       -- Verwendungszweck, trimmed
    counterparty_name     TEXT,
    counterparty_iban     TEXT,                           -- as delivered; not always an IBAN
    counterparty_bic      TEXT,
    creditor_id           TEXT,                           -- Gläubiger-ID
    mandate_reference     TEXT,
    end_to_end_reference  TEXT,                           -- Kundenreferenz (End-to-End)
    collector_reference   TEXT,                           -- Sammlerreferenz
    bank_category         TEXT,                           -- the bank's own category, a hint only
    source                TEXT NOT NULL CHECK (source IN ('csv', 'pdf', 'fints', 'manual')),
    import_file_id        INTEGER REFERENCES import_file (id),   -- file whose content the fields hold
    dedup_key             TEXT NOT NULL CHECK (dedup_key <> ''),
    transfer_account_id   INTEGER REFERENCES account (id),    -- set if counterparty is an own account
    created_at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (account_id, dedup_key),
    CHECK ((source IN ('manual', 'fints')) OR import_file_id IS NOT NULL),
    CHECK (transfer_account_id IS NULL OR transfer_account_id <> account_id),
    CHECK (value_date_raw IS NULL OR value_date IS NULL)
);
CREATE INDEX ix_bank_transaction_account_date ON bank_transaction (account_id, booking_date, amount_cents);
CREATE INDEX ix_bank_transaction_date ON bank_transaction (booking_date);
CREATE INDEX ix_bank_transaction_counterparty_iban ON bank_transaction (counterparty_iban)
    WHERE counterparty_iban IS NOT NULL;
CREATE INDEX ix_bank_transaction_creditor ON bank_transaction (creditor_id, mandate_reference)
    WHERE creditor_id IS NOT NULL;
CREATE INDEX ix_bank_transaction_import_file ON bank_transaction (import_file_id);

-- Provenance: every file row (CSV line, PDF statement block) that delivered or confirmed a booking.
CREATE TABLE transaction_source (
    import_file_id   INTEGER NOT NULL REFERENCES import_file (id),
    source_line      INTEGER NOT NULL CHECK (source_line >= 1),   -- CSV line / PDF block number
    source_page      INTEGER CHECK (source_page IS NULL OR source_page >= 1),  -- PDF page
    transaction_id   INTEGER NOT NULL REFERENCES bank_transaction (id),
    match_kind       TEXT NOT NULL CHECK (match_kind IN ('new', 'same_text', 'same_amount')),
    raw              TEXT NOT NULL,                       -- the original row / statement block
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (import_file_id, source_line)
);
-- Two rows of one file are never the same booking: a file confirms a booking with at most one row.
CREATE UNIQUE INDEX ux_transaction_source_transaction_file ON transaction_source (transaction_id, import_file_id);

CREATE TABLE balance_checkpoint (
    id               INTEGER PRIMARY KEY,
    account_id       INTEGER NOT NULL REFERENCES account (id),
    balance_date     TEXT NOT NULL CHECK (date(balance_date) IS balance_date),  -- end of this day
    balance_cents    INTEGER NOT NULL CHECK (typeof(balance_cents) = 'integer'),
    source           TEXT NOT NULL CHECK (source IN ('pdf', 'csv', 'fints', 'manual')),
    import_file_id   INTEGER REFERENCES import_file (id),
    statement_ref    TEXT,                                -- e.g. 'Auszug 7/2020'
    note             TEXT,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    -- One balance per file and day. Several files may state a balance for the same day (the
    -- closing balance of statement n is the opening balance of statement n+1, two exports of
    -- one day): all are kept, and differing values are a finding of the reconciliation.
    UNIQUE (account_id, balance_date, import_file_id),
    CHECK ((source = 'manual') = (import_file_id IS NULL) OR source = 'fints')
);
-- NULLs are distinct in a UNIQUE constraint: one manual balance per account and day
CREATE UNIQUE INDEX ux_balance_checkpoint_manual ON balance_checkpoint (account_id, balance_date)
    WHERE import_file_id IS NULL AND source = 'manual';
CREATE INDEX ix_balance_checkpoint_import_file ON balance_checkpoint (import_file_id);

-- ===== categories ===============================================================================

CREATE TABLE category (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL CHECK (length(trim(name)) > 0),
    parent_id  INTEGER REFERENCES category (id),
    kind       TEXT NOT NULL CHECK (kind IN ('expense', 'income', 'transfer', 'neutral')),
    note       TEXT,
    CHECK (parent_id IS NULL OR parent_id <> id)
);
CREATE UNIQUE INDEX ux_category_parent_name ON category (ifnull(parent_id, 0), name);

CREATE TABLE category_rule (
    id                    INTEGER PRIMARY KEY,
    category_id           INTEGER NOT NULL REFERENCES category (id) ON DELETE CASCADE,
    name                  TEXT NOT NULL,                  -- why the rule exists
    priority              INTEGER NOT NULL DEFAULT 100,   -- lower wins
    active                INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    -- conditions: all non-NULL ones must match (AND); patterns are case-insensitive regexes
    account_id            INTEGER REFERENCES account (id) ON DELETE CASCADE,
    direction             TEXT CHECK (direction IS NULL OR direction IN ('debit', 'credit')),
    counterparty_pattern  TEXT,
    purpose_pattern       TEXT,
    booking_text_pattern  TEXT,
    counterparty_iban     TEXT,
    creditor_id           TEXT,
    mandate_reference     TEXT,
    amount_min_cents      INTEGER CHECK (typeof(amount_min_cents) IN ('integer', 'null')),  -- on the signed amount
    amount_max_cents      INTEGER CHECK (typeof(amount_max_cents) IN ('integer', 'null')),
    created_at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (coalesce(counterparty_pattern, purpose_pattern, booking_text_pattern, counterparty_iban,
                    creditor_id, mandate_reference) IS NOT NULL
           OR amount_min_cents IS NOT NULL OR amount_max_cents IS NOT NULL),
    CHECK (amount_min_cents IS NULL OR amount_max_cents IS NULL OR amount_min_cents <= amount_max_cents)
);
CREATE INDEX ix_category_rule_priority ON category_rule (active, priority);

-- At most one rule assignment and one manual assignment per booking; the manual one wins.
-- No ON DELETE on the booking: a manual assignment never vanishes silently.
CREATE TABLE transaction_category (
    transaction_id  INTEGER NOT NULL REFERENCES bank_transaction (id),
    category_id     INTEGER NOT NULL REFERENCES category (id),
    rule_id         INTEGER REFERENCES category_rule (id) ON DELETE CASCADE,
    assigned_by     TEXT NOT NULL CHECK (assigned_by IN ('rule', 'manual')),
    assigned_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (transaction_id, assigned_by),
    CHECK ((assigned_by = 'rule') = (rule_id IS NOT NULL))
);
CREATE INDEX ix_transaction_category_category ON transaction_category (category_id);

-- ===== akten index (rebuildable from akten/) ====================================================

CREATE TABLE contract (
    akte_key                 TEXT PRIMARY KEY,            -- '<bereich>/<akte>', e.g. 'versicherung/generali_kfz'
    area                     TEXT NOT NULL,               -- bereich: versicherung, bank, haus, ...
    title                    TEXT NOT NULL,
    provider                 TEXT,
    kind                     TEXT,                        -- Art, e.g. 'kfz_haftpflicht', 'strom'
    contract_number          TEXT,
    start_date               TEXT CHECK (start_date IS NULL OR date(start_date) IS start_date),
    end_date                 TEXT CHECK (end_date IS NULL OR date(end_date) IS end_date),
    term_months              INTEGER CHECK (term_months IS NULL OR term_months > 0),
    notice_period_months     INTEGER CHECK (notice_period_months IS NULL OR notice_period_months >= 0),
    notice_text              TEXT,                        -- the clause as written, if irregular
    payment_interval_months  INTEGER CHECK (payment_interval_months IS NULL
                                            OR payment_interval_months IN (1, 2, 3, 6, 12)),
    status                   TEXT NOT NULL DEFAULT 'active'
                                 CHECK (status IN ('active', 'cancelled', 'ended', 'topic')),
    akte_toml_sha256         TEXT,                        -- change detection for the sync
    indexed_at               TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (substr(akte_key, 1, length(area) + 1) = area || '/' AND length(akte_key) > length(area) + 1)
);

CREATE TABLE contract_payee (
    id                    INTEGER PRIMARY KEY,
    akte_key              TEXT NOT NULL REFERENCES contract (akte_key) ON DELETE CASCADE ON UPDATE CASCADE,
    iban                  TEXT,
    creditor_id           TEXT,
    mandate_reference     TEXT,
    counterparty_pattern  TEXT,                           -- case-insensitive regex on the name
    CHECK (coalesce(iban, creditor_id, mandate_reference, counterparty_pattern) IS NOT NULL)
);
CREATE INDEX ix_contract_payee_akte ON contract_payee (akte_key);

CREATE TABLE contract_premium (
    id                 INTEGER PRIMARY KEY,
    akte_key           TEXT NOT NULL REFERENCES contract (akte_key) ON DELETE CASCADE ON UPDATE CASCADE,
    valid_from         TEXT NOT NULL CHECK (date(valid_from) IS valid_from),
    valid_to           TEXT CHECK (valid_to IS NULL OR date(valid_to) IS valid_to),
    amount_cents       INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer'),  -- per payment interval, positive
    interval_months    INTEGER NOT NULL CHECK (interval_months IN (1, 2, 3, 6, 12)),
    source             TEXT NOT NULL CHECK (source IN ('akte', 'buchung')),
    document_path      TEXT,                              -- evidence for source 'akte'
    transaction_id     INTEGER REFERENCES bank_transaction (id) ON DELETE SET NULL,  -- for 'buchung'
    note               TEXT,
    UNIQUE (akte_key, valid_from, source),
    CHECK (valid_to IS NULL OR valid_from <= valid_to)
);

CREATE TABLE document (
    path           TEXT PRIMARY KEY,                      -- relative to the repo, '/'-separated
    sha256         TEXT NOT NULL CHECK (length(sha256) = 64),
    akte_key       TEXT REFERENCES contract (akte_key) ON DELETE SET NULL ON UPDATE CASCADE,
    document_date  TEXT CHECK (document_date IS NULL OR date(document_date) IS document_date),
    kind           TEXT NOT NULL,                         -- police, rechnung, angebot, antrag, ...
    title          TEXT NOT NULL,
    size_bytes     INTEGER NOT NULL CHECK (size_bytes >= 0),
    indexed_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX ix_document_sha256 ON document (sha256);
CREATE INDEX ix_document_akte ON document (akte_key, document_date);

-- ===== links that must survive an index rebuild (no FK to index tables) =========================
-- No ON DELETE on the booking (a link never vanishes silently). 'rejected' = Gunnar refused an
-- automatic link; it stays as a row so the next sync does not propose it again.

CREATE TABLE document_link (
    id               INTEGER PRIMARY KEY,
    document_path    TEXT NOT NULL,                       -- as document.path; re-attached via sha256 on rename
    document_sha256  TEXT NOT NULL CHECK (length(document_sha256) = 64),
    transaction_id   INTEGER NOT NULL REFERENCES bank_transaction (id),
    linked_by        TEXT NOT NULL CHECK (linked_by IN ('manual', 'auto')),
    rejected         INTEGER NOT NULL DEFAULT 0 CHECK (rejected IN (0, 1)),
    note             TEXT,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (document_path, transaction_id),
    CHECK (rejected = 0 OR linked_by = 'auto')
);
CREATE INDEX ix_document_link_transaction ON document_link (transaction_id);
CREATE INDEX ix_document_link_sha256 ON document_link (document_sha256);

CREATE TABLE contract_transaction (
    id               INTEGER PRIMARY KEY,
    akte_key         TEXT NOT NULL,                       -- as contract.akte_key
    transaction_id   INTEGER NOT NULL REFERENCES bank_transaction (id),
    linked_by        TEXT NOT NULL CHECK (linked_by IN ('manual', 'auto')),
    rejected         INTEGER NOT NULL DEFAULT 0 CHECK (rejected IN (0, 1)),
    note             TEXT,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (akte_key, transaction_id),
    CHECK (rejected = 0 OR linked_by = 'auto')
);
CREATE INDEX ix_contract_transaction_transaction ON contract_transaction (transaction_id);
