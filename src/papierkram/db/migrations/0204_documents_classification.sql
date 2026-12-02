-- 0204 (documents): the classification of a document - importance 1..10, category and sub-category from
-- regeln/einstufung.toml - and who set it (docs/data_model.md, "Dokumentenarchiv"). Index columns like those of
-- 0203: the sidecar keys wichtigkeit, kategorie, unterkategorie and the table [einstufung] are the truth,
-- 'papierkram dokumente reindex' refills them. A sidecar with these keys could not be indexed before this
-- migration (the codec refused them as unknown), so the defaults are the true values of every existing row.

ALTER TABLE document ADD COLUMN importance INTEGER                         -- wichtigkeit, NULL = not classified
    CHECK (importance IS NULL OR (typeof(importance) = 'integer' AND importance BETWEEN 1 AND 10));
ALTER TABLE document ADD COLUMN category TEXT NOT NULL DEFAULT '';         -- kategorie (key), '' = none
ALTER TABLE document ADD COLUMN subcategory TEXT NOT NULL DEFAULT '';      -- unterkategorie (key), '' = none
ALTER TABLE document ADD COLUMN classification_source TEXT NOT NULL DEFAULT ''   -- [einstufung] quelle
    CHECK (classification_source IN ('', 'api', 'geschaetzt'));
ALTER TABLE document ADD COLUMN classification_hand TEXT NOT NULL DEFAULT '';    -- fields set by hand, comma-separated
CREATE INDEX ix_document_importance ON document (importance) WHERE importance IS NOT NULL;
CREATE INDEX ix_document_category ON document (category, subcategory) WHERE category <> '';
