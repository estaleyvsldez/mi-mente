-- Platform database: users, progress and lab bookkeeping.
-- Lab databases live in a SEPARATE PostgreSQL cluster and never hold user accounts.

CREATE TABLE users (
    id            uuid PRIMARY KEY,
    email         text UNIQUE CHECK (email IS NULL OR length(email) <= 254),
    password_hash text,
    display_name  text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 40),
    is_guest      boolean NOT NULL DEFAULT false,
    onboarded     boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (is_guest OR (email IS NOT NULL AND password_hash IS NOT NULL))
);

CREATE TABLE refresh_tokens (
    id          uuid PRIMARY KEY,
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id   uuid NOT NULL,
    token_hash  bytea NOT NULL UNIQUE,
    expires_at  timestamptz NOT NULL,
    revoked_at  timestamptz
);
CREATE INDEX refresh_tokens_family ON refresh_tokens(family_id);

CREATE TABLE competency_state (
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    competency  text NOT NULL,
    p_known     double precision NOT NULL DEFAULT 0.1 CHECK (p_known BETWEEN 0 AND 1),
    evidence    integer NOT NULL DEFAULT 0,
    unassisted  integer NOT NULL DEFAULT 0,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, competency)
);

CREATE TABLE xp_ledger (
    id         bigserial PRIMARY KEY,
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount     integer NOT NULL,
    reason     text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX xp_ledger_user ON xp_ledger(user_id);

CREATE TABLE node_progress (
    user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    node_id      text NOT NULL,
    completed_at timestamptz,
    best_grade   text,
    best_score   integer,
    plays        integer NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, node_id)
);

CREATE TABLE achievements (
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code        text NOT NULL,
    unlocked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, code)
);

CREATE TABLE lab_sessions (
    id           uuid PRIMARY KEY,
    user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dataset      text NOT NULL,
    db_name      text NOT NULL UNIQUE,
    role_name    text NOT NULL UNIQUE,
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_used_at timestamptz NOT NULL DEFAULT now(),
    ended_at     timestamptz
);
CREATE INDEX lab_sessions_open ON lab_sessions(last_used_at) WHERE ended_at IS NULL;

CREATE TABLE mission_attempts (
    id             uuid PRIMARY KEY,
    user_id        uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mission_id     text NOT NULL,
    variant        jsonb NOT NULL,
    lab_session_id uuid REFERENCES lab_sessions(id) ON DELETE SET NULL,
    meeting_choice text,
    hints_used     integer NOT NULL DEFAULT 0,
    runs           integer NOT NULL DEFAULT 0,
    errors         integer NOT NULL DEFAULT 0,
    explored       boolean NOT NULL DEFAULT false,
    submissions    integer NOT NULL DEFAULT 0,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    passed         boolean,
    grade          text,
    score          integer,
    report         jsonb
);
CREATE INDEX mission_attempts_user ON mission_attempts(user_id, mission_id);

CREATE TABLE lesson_answers (
    user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lesson_id  text NOT NULL,
    step_id    text NOT NULL,
    tries      integer NOT NULL DEFAULT 0,
    correct    boolean NOT NULL DEFAULT false,
    PRIMARY KEY (user_id, lesson_id, step_id)
);
