-- depot module: securities, depot snapshots (one per export) and their positions.
-- The depot itself is a row of 'account' (kind 'depot'); the raw export is a row of 'import_file'.
-- Money: integer cents. Per-unit prices (cost price, price) may have up to 6 decimals and are stored
-- exactly as integers in millionths of the currency unit (*_micro). Quantities are exact decimal text.
-- Times come from the export file and are Europe/Berlin local time ('YYYY-MM-DDTHH:MM:SS', no zone).

CREATE TABLE security (
    id          INTEGER PRIMARY KEY,
    wkn         TEXT NOT NULL UNIQUE CHECK (length(wkn) > 0),
    isin        TEXT UNIQUE CHECK (isin IS NULL OR (length(isin) = 12 AND isin = upper(isin))),
    name        TEXT NOT NULL CHECK (length(name) > 0),   -- as first delivered
    kind        TEXT NOT NULL CHECK (length(kind) > 0),   -- Gattung as delivered: Aktie, ETF, Zertifikat, ...
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE depot_snapshot (
    id                  INTEGER PRIMARY KEY,
    account_id          INTEGER NOT NULL REFERENCES account (id),
    import_file_id      INTEGER NOT NULL UNIQUE REFERENCES import_file (id),
    exported_at         TEXT NOT NULL CHECK (datetime(exported_at) IS NOT NULL AND length(exported_at) = 19),
    total_value_cents   INTEGER NOT NULL CHECK (typeof(total_value_cents) = 'integer'),
    total_gain_cents    INTEGER NOT NULL CHECK (typeof(total_gain_cents) = 'integer'),   -- since purchase, as stated
    total_today_cents   INTEGER NOT NULL CHECK (typeof(total_today_cents) = 'integer'),  -- today's change, as stated
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (account_id, exported_at)
);

CREATE TABLE depot_position (
    id                   INTEGER PRIMARY KEY,
    snapshot_id          INTEGER NOT NULL REFERENCES depot_snapshot (id) ON DELETE CASCADE,
    security_id          INTEGER NOT NULL REFERENCES security (id),
    quantity             TEXT NOT NULL CHECK (typeof(quantity) = 'text' AND length(quantity) > 0),  -- exact decimal, '.' separator
    cost_price_micro     INTEGER NOT NULL CHECK (typeof(cost_price_micro) = 'integer'),   -- per unit incl. costs, 1e-6 EUR
    cost_value_cents     INTEGER NOT NULL CHECK (typeof(cost_value_cents) = 'integer'),
    price_micro          INTEGER NOT NULL CHECK (typeof(price_micro) = 'integer'),        -- per unit, 1e-6 EUR
    price_at             TEXT NOT NULL CHECK (datetime(price_at) IS NOT NULL AND length(price_at) = 19),
    venue                TEXT NOT NULL,
    value_cents          INTEGER NOT NULL CHECK (typeof(value_cents) = 'integer'),
    today_change_cents   INTEGER NOT NULL CHECK (typeof(today_change_cents) = 'integer'),
    gain_cents           INTEGER NOT NULL CHECK (typeof(gain_cents) = 'integer'),         -- since purchase, as stated
    UNIQUE (snapshot_id, security_id)
);
CREATE INDEX ix_depot_position_security ON depot_position (security_id, snapshot_id);
