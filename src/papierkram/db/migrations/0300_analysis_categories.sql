-- analysis: category and category_rule become the index of regeln/kategorien.toml and regeln/regeln.toml
-- (rebuilt on every 'finanz categorize'); finding_decision holds Gunnar's decisions on findings.

-- ===== category: the taxonomy columns of kategorien.toml ===========================================

ALTER TABLE category ADD COLUMN path TEXT;            -- 'Versicherung/Kfz', identity of a file category
ALTER TABLE category ADD COLUMN role TEXT;            -- machine-readable meaning (Category.ROLES)
ALTER TABLE category ADD COLUMN fixed INTEGER NOT NULL DEFAULT 0 CHECK (fixed IN (0, 1));
ALTER TABLE category ADD COLUMN insurance_kind TEXT;  -- only below role 'versicherung'
CREATE UNIQUE INDEX ux_category_path ON category (path) WHERE path IS NOT NULL;

-- ===== category_rule: rebuilt, so that structural conditions alone make a rule =====================
-- (the CHECK of 0001 demands a pattern, IBAN, creditor id, mandate or amount bound; SQLite cannot
-- change a CHECK in place: create new, copy, drop, rename, recreate the indexes)

CREATE TABLE category_rule_new (
    id                    INTEGER PRIMARY KEY,
    category_id           INTEGER NOT NULL REFERENCES category (id) ON DELETE CASCADE,
    name                  TEXT NOT NULL,                  -- unique, stable name of the rule
    priority              INTEGER NOT NULL DEFAULT 100,   -- lower wins (= position in regeln.toml)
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
    account_kind          TEXT,                           -- kind of the booking's account (account.kind)
    own_account_kind      TEXT,                           -- transfer to/from an own account of this kind, 'any'
    via_pattern           TEXT,                           -- regex on the intermediary label (Counterparty.via)
    CHECK (coalesce(counterparty_pattern, purpose_pattern, booking_text_pattern, counterparty_iban,
                    creditor_id, mandate_reference, account_kind, own_account_kind, via_pattern) IS NOT NULL
           OR amount_min_cents IS NOT NULL OR amount_max_cents IS NOT NULL),
    CHECK (amount_min_cents IS NULL OR amount_max_cents IS NULL OR amount_min_cents <= amount_max_cents)
);

-- names become unique: a duplicate of an older rule keeps its rows but gets ' (#<id>)' appended
INSERT INTO category_rule_new (id, category_id, name, priority, active, account_id, direction,
                               counterparty_pattern, purpose_pattern, booking_text_pattern, counterparty_iban,
                               creditor_id, mandate_reference, amount_min_cents, amount_max_cents, created_at)
SELECT r.id, r.category_id,
       CASE WHEN EXISTS (SELECT 1 FROM category_rule o WHERE o.name = r.name AND o.id < r.id)
            THEN r.name || ' (#' || r.id || ')' ELSE r.name END,
       r.priority, r.active, r.account_id, r.direction, r.counterparty_pattern, r.purpose_pattern,
       r.booking_text_pattern, r.counterparty_iban, r.creditor_id, r.mandate_reference, r.amount_min_cents,
       r.amount_max_cents, r.created_at
FROM category_rule r;

DROP TABLE category_rule;
ALTER TABLE category_rule_new RENAME TO category_rule;
CREATE INDEX ix_category_rule_priority ON category_rule (active, priority);
CREATE UNIQUE INDEX ux_category_rule_name ON category_rule (name);

-- ===== finding_decision: Gunnar's decision on a finding of the analysis (truth, not derived) =======

CREATE TABLE finding_decision (
    finding_key  TEXT PRIMARY KEY,                    -- stable key of the finding
    decision     TEXT NOT NULL CHECK (decision IN ('gewollt', 'erledigt', 'falsch')),
    note         TEXT,
    decided_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
