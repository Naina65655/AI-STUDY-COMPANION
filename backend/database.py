import os

import psycopg
from psycopg.rows import dict_row


def get_db_connection():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required. Configure it to use Neon PostgreSQL.")

    conn = psycopg.connect(database_url, row_factory=dict_row)
    return conn


def create_tables():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    fullname TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS timetable (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    day TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    duration NUMERIC,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS subjects (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    subject_name TEXT NOT NULL,
                    assignment_or_exam TEXT NOT NULL,
                    deadline TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS quiz_results (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    subject TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    total INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cur.execute("ALTER TABLE timetable ADD COLUMN IF NOT EXISTS user_id INTEGER")
            cur.execute("ALTER TABLE subjects ADD COLUMN IF NOT EXISTS user_id INTEGER")
            cur.execute("ALTER TABLE quiz_results ADD COLUMN IF NOT EXISTS user_id INTEGER")
            cur.execute("ALTER TABLE timetable ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            cur.execute("ALTER TABLE subjects ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")

            # Rows cannot be safely assigned to a student during migration.
            # Remove unowned legacy rows before making ownership mandatory.
            cur.execute("DELETE FROM timetable WHERE user_id IS NULL")
            cur.execute("DELETE FROM subjects WHERE user_id IS NULL")
            cur.execute("DELETE FROM quiz_results WHERE user_id IS NULL")

            cur.execute("ALTER TABLE timetable ALTER COLUMN user_id SET NOT NULL")
            cur.execute("ALTER TABLE subjects ALTER COLUMN user_id SET NOT NULL")
            cur.execute("ALTER TABLE quiz_results ALTER COLUMN user_id SET NOT NULL")

            cur.execute("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'timetable_user_id_fkey'
                    ) THEN
                        ALTER TABLE timetable
                        ADD CONSTRAINT timetable_user_id_fkey
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
                    END IF;
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'subjects_user_id_fkey'
                    ) THEN
                        ALTER TABLE subjects
                        ADD CONSTRAINT subjects_user_id_fkey
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
                    END IF;
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'quiz_results_user_id_fkey'
                    ) THEN
                        ALTER TABLE quiz_results
                        ADD CONSTRAINT quiz_results_user_id_fkey
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
                    END IF;
                END
                $$;
            """)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_timetable_user_id ON timetable(user_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_subjects_user_id ON subjects(user_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_quiz_results_user_id ON quiz_results(user_id)")
        conn.commit()
    finally:
        conn.close()