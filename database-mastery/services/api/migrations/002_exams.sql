-- Stage 2: territory exams (SQL City). One row per attempt; answers keep the latest graded submission per task.
CREATE TABLE exam_attempts (
    id             uuid PRIMARY KEY,
    user_id        uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    exam_id        text NOT NULL,
    variant        jsonb NOT NULL,
    lab_session_id uuid REFERENCES lab_sessions(id) ON DELETE SET NULL,
    answers        jsonb NOT NULL DEFAULT '{}'::jsonb,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    passed         boolean,
    score          integer
);
CREATE INDEX exam_attempts_user ON exam_attempts(user_id, exam_id);
