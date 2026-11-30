-- 0200 (documents): the document archive daten/dokumente/ (docs/data_model.md, "Dokumentenarchiv").
-- The sidecars (<stem>.md next to each original) are the truth; these tables are an index of them,
-- rebuilt by 'finanz dokumente reindex' and refreshed before every reading command.
-- The old index 'document' of akten/ (0001) is dropped: an index, nothing is lost.
-- document_link (0001, truth) stays: document_path is now the index path of an archived original
-- ('dokumente/<jahr>/<datei>'); rows whose path is gone are re-pointed via document_sha256.

DROP TABLE document;

CREATE TABLE document (
    sha256                TEXT PRIMARY KEY CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    path                  TEXT NOT NULL UNIQUE,                -- 'dokumente/<jahr>/<datei>', relative to the data dir
    sidecar_sha256        TEXT NOT NULL CHECK (length(sidecar_sha256) = 64),
    original_name         TEXT NOT NULL,
    received_on           TEXT NOT NULL CHECK (date(received_on) IS received_on),
    document_date         TEXT CHECK (document_date IS NULL OR date(document_date) IS document_date),
    sender                TEXT NOT NULL,
    title                 TEXT NOT NULL,
    summary               TEXT NOT NULL,
    amount_cents          INTEGER CHECK (amount_cents IS NULL OR typeof(amount_cents) = 'integer'),
    due_date              TEXT CHECK (due_date IS NULL OR date(due_date) IS due_date),
    deadline              TEXT CHECK (deadline IS NULL OR date(deadline) IS deadline),
    deadline_text         TEXT NOT NULL,
    action                TEXT NOT NULL,                       -- '' = nothing to do
    pages                 INTEGER CHECK (pages IS NULL OR (typeof(pages) = 'integer' AND pages >= 0)),
    size_bytes            INTEGER NOT NULL CHECK (typeof(size_bytes) = 'integer' AND size_bytes >= 0),
    local_only            INTEGER NOT NULL DEFAULT 0 CHECK (local_only IN (0, 1)),
    transcription_source  TEXT NOT NULL CHECK (transcription_source IN ('api', 'lokal')),
    transcription_model   TEXT NOT NULL,
    prompt_version        INTEGER NOT NULL CHECK (typeof(prompt_version) = 'integer' AND prompt_version >= 0),
    transcribed_on        TEXT NOT NULL CHECK (date(transcribed_on) IS transcribed_on),
    input_tokens          INTEGER NOT NULL CHECK (typeof(input_tokens) = 'integer' AND input_tokens >= 0),
    output_tokens         INTEGER NOT NULL CHECK (typeof(output_tokens) = 'integer' AND output_tokens >= 0),
    indexed_at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX ix_document_date ON document (document_date);

CREATE TABLE document_tag (
    sha256   TEXT NOT NULL REFERENCES document (sha256) ON DELETE CASCADE,
    tag_key  TEXT NOT NULL CHECK (tag_key <> '' AND tag_key NOT GLOB '*[^a-z0-9-]*'),
    tag      TEXT NOT NULL,                                    -- spelling as in the sidecar
    PRIMARY KEY (sha256, tag_key)
);
CREATE INDEX ix_document_tag_key ON document_tag (tag_key);

-- no FK to contract: contract is an index rebuilt by 'akten sync'; an unknown Akte is reported
CREATE TABLE document_akte (
    sha256    TEXT NOT NULL REFERENCES document (sha256) ON DELETE CASCADE,
    akte_key  TEXT NOT NULL,
    PRIMARY KEY (sha256, akte_key)
);
CREATE INDEX ix_document_akte_key ON document_akte (akte_key);

CREATE TABLE document_reference (
    sha256    TEXT NOT NULL REFERENCES document (sha256) ON DELETE CASCADE,
    position  INTEGER NOT NULL CHECK (position >= 1),
    kind      TEXT NOT NULL,
    value     TEXT NOT NULL,
    PRIMARY KEY (sha256, position)
);
CREATE INDEX ix_document_reference_value ON document_reference (value);

-- folded: title, sender, summary, tags, refs and body once more in the German folding of
-- core/text_folding.py ('Müller' -> 'Mueller', 'Straße' -> 'Strasse'); '' when that changes nothing.
-- The search asks for every word as typed and folded, so 'mueller' finds 'Müller' and the other way round.
CREATE VIRTUAL TABLE document_fts USING fts5(
    sha256 UNINDEXED, title, sender, summary, tags, refs, body, folded,
    tokenize = 'unicode61 remove_diacritics 2'
);
