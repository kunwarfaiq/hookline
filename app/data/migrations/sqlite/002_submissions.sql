CREATE TABLE submissions (
    id              TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL,
    widget_id       TEXT NOT NULL,
    data            TEXT NOT NULL,
    data_hash       TEXT NOT NULL,
    country         TEXT,
    country_code    TEXT,
    city            TEXT,
    geo_provider    TEXT,
    origin          TEXT,
    idempotency_key TEXT,
    created_at      TEXT NOT NULL,
    -- the database refuses a submission filed under a tenant that does not own the widget
    FOREIGN KEY (widget_id, tenant_id) REFERENCES widgets (id, tenant_id) ON DELETE CASCADE,
    UNIQUE (widget_id, idempotency_key)
);
CREATE INDEX submissions_by_tenant ON submissions (tenant_id, created_at);
CREATE INDEX submissions_by_widget ON submissions (widget_id, created_at);

CREATE TABLE spam_blocked (
    widget_id TEXT NOT NULL REFERENCES widgets (id) ON DELETE CASCADE,
    day       TEXT NOT NULL,
    count     INTEGER NOT NULL,
    PRIMARY KEY (widget_id, day)
);
