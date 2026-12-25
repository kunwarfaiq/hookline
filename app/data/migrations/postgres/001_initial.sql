-- The same tables as the SQLite migrations. Times are fixed-width UTC text; COLLATE "C" compares
-- them byte by byte, which is both the right order and the fastest one.
CREATE TABLE tenants (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE, -- always stored in lower case
    password_hash TEXT NOT NULL,
    created_at    TEXT COLLATE "C" NOT NULL
);

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    tenant_id  TEXT NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
    expires_at TEXT COLLATE "C" NOT NULL
);
CREATE INDEX sessions_by_tenant ON sessions (tenant_id);

CREATE TABLE widgets (
    id          TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
    type        TEXT NOT NULL,
    title       TEXT NOT NULL,
    description TEXT NOT NULL,
    fields      TEXT NOT NULL,
    button_text TEXT NOT NULL,
    display     TEXT NOT NULL,
    created_at  TEXT COLLATE "C" NOT NULL,
    updated_at  TEXT COLLATE "C" NOT NULL,
    UNIQUE (id, tenant_id)
);
CREATE INDEX widgets_by_tenant ON widgets (tenant_id, created_at);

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
    created_at      TEXT COLLATE "C" NOT NULL,
    -- the database refuses a submission filed under a tenant that does not own the widget
    FOREIGN KEY (widget_id, tenant_id) REFERENCES widgets (id, tenant_id) ON DELETE CASCADE,
    UNIQUE (widget_id, idempotency_key)
);
CREATE INDEX submissions_by_tenant ON submissions (tenant_id, created_at);
CREATE INDEX submissions_by_widget ON submissions (widget_id, created_at);

CREATE TABLE spam_blocked (
    widget_id TEXT NOT NULL REFERENCES widgets (id) ON DELETE CASCADE,
    day       TEXT COLLATE "C" NOT NULL,
    count     INTEGER NOT NULL,
    PRIMARY KEY (widget_id, day)
);

CREATE TABLE jobs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    submission_id TEXT NOT NULL UNIQUE REFERENCES submissions (id) ON DELETE CASCADE,
    status        TEXT NOT NULL CHECK (status IN ('pending', 'running', 'done', 'dead')),
    attempts      INTEGER NOT NULL DEFAULT 0,
    run_at        TEXT COLLATE "C" NOT NULL,
    last_error    TEXT
);
CREATE INDEX jobs_due ON jobs (status, run_at);
