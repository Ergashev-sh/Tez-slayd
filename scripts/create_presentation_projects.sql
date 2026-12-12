CREATE TABLE IF NOT EXISTS presentation_projects (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT,
    project_key TEXT NOT NULL UNIQUE,
    theme_id TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_presentation_projects_user
    ON presentation_projects (telegram_id, updated_at DESC);
