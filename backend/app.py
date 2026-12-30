import os
import json
import re
import time
from datetime import datetime
from pathlib import Path
from flask import (
    Flask, request, jsonify, render_template,
    redirect, url_for, session, flash
)
from dotenv import load_dotenv
from google import genai
from google.genai import types
from werkzeug.security import check_password_hash
from backend.database import create_tables, get_db_connection
from auth import auth

# Project folder
BASE_DIR = Path(__file__).resolve().parent.parent

# Load API key from main project folder
load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("GEMINI_API_KEY")

# Initialize Gemini only when API key exists
client = genai.Client(api_key=api_key) if api_key else None

GEMINI_MODELS = [
    os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.5-flash-lite"),
    os.getenv("GEMINI_SECONDARY_MODEL", "gemini-3.6-flash"),
    os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.8-flash"),
]
GEMINI_MODELS = list(dict.fromkeys(GEMINI_MODELS))
GEMINI_REQUEST_TIMEOUT_MS = int(os.getenv("GEMINI_REQUEST_TIMEOUT_MS", "15000"))


def is_503_error(error):
    status_code = getattr(error, "status_code", None)
    code = getattr(error, "code", None)
    response = getattr(error, "response", None)
    response_status = getattr(response, "status_code", None)
    error_text = str(error).lower()
    return (
        status_code == 503
        or code == 503
        or response_status == 503
        or "503" in error_text
        or "unavailable" in error_text
    )


def is_timeout_error(error):
    error_text = str(error).lower()
    return (
        "timed out" in error_text
        or "timeout" in error_text
        or getattr(error, "status_code", None) == 504
    )


def generate_gemini_text(prompt, max_output_tokens=900, response_mime_type=None):
    """Try the fastest Flash models, disabling extra reasoning and request retries."""
    if client is None:
        raise RuntimeError("Gemini API key is missing")

    last_error = None
    config = types.GenerateContentConfig(
        temperature=0.2,
        max_output_tokens=max_output_tokens,
        thinking_config=types.ThinkingConfig(
            thinking_level=types.ThinkingLevel.MINIMAL,
            include_thoughts=False
        ),
        http_options=types.HttpOptions(timeout=GEMINI_REQUEST_TIMEOUT_MS),
        response_mime_type=response_mime_type
    )

    for model_name in GEMINI_MODELS:
        try:
            return client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config
            )
        except Exception as error:
            last_error = error
            print(f"Gemini {model_name} failed:", error)

            if is_503_error(error) or is_timeout_error(error):
                continue

            raise

    raise RuntimeError("Gemini is temporarily unavailable") from last_error

# Flask application
app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)

app.secret_key = os.getenv("SECRET_KEY", "temporary-development-key")

app.register_blueprint(auth)

create_tables()


def current_user_id():
    return session.get("user_id")


def require_login():
    user_id = current_user_id()
    if user_id is None:
        return None, jsonify({"error": "Unauthorized."}), 401
    return user_id, None, None


def require_page_login():
    if current_user_id() is None:
        return redirect(url_for("auth.login"))
    return None


def calculate_duration_hours(start_time, end_time):
    start = datetime.strptime(start_time.strip(), "%H:%M")
    end = datetime.strptime(end_time.strip(), "%H:%M")
    start_minutes = start.hour * 60 + start.minute
    end_minutes = end.hour * 60 + end.minute
    if end_minutes <= start_minutes:
        return None
    return round((end_minutes - start_minutes) / 60, 1)


def clean_subject_name(subject_name):
    return " ".join(subject_name.split()).title()

# Open existing Study Planner
@app.route("/")
def home():
    return render_template("login.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    conn = get_db_connection()
    try:
        user = conn.execute(
            "SELECT id, fullname, email, password FROM users WHERE email = %s",
            (email,)
        ).fetchone()
    finally:
        conn.close()

    if not user or not check_password_hash(user["password"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session.clear()
    session["user_id"] = user["id"]
    session["fullname"] = user["fullname"]
    session["email"] = user["email"]

    return jsonify({
        "status": "success",
        "redirect": "/dashboard"
    }), 200

@app.route("/timetable")
@app.route("/timetable.html")
def timetable():
    redirect_response = require_page_login()
    if redirect_response:
        return redirect_response
    return render_template("timetable.html")

# Dashboard
@app.route("/dashboard")
@app.route("/dashboard.html")
def dashboard():
    redirect_response = require_page_login()
    if redirect_response:
        return redirect_response
    return render_template("dashboard.html")

# Subjects & Deadlines
@app.route("/subject")
@app.route("/subject.html")
@app.route("/subjects")
def subject():
    redirect_response = require_page_login()
    if redirect_response:
        return redirect_response
    return render_template("subject.html")

# Notes
@app.route("/notes")
@app.route("/notes.html")
def notes():
    redirect_response = require_page_login()
    if redirect_response:
        return redirect_response
    return render_template("notes.html")

# Quiz
@app.route("/quiz")
@app.route("/quiz.html")
def quiz():
    redirect_response = require_page_login()
    if redirect_response:
        return redirect_response
    return render_template("quiz.html")

# Result
@app.route("/result")
@app.route("/result.html")
def result():
    redirect_response = require_page_login()
    if redirect_response:
        return redirect_response
    return render_template("result.html")

# Gemini AI summarization
@app.route("/summarize", methods=["POST"])
def summarize():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    if client is None:
        return jsonify({
            "error": "Gemini API key is missing. Check your .env file."
        }), 503

    data = request.get_json(silent=True) or {}
    notes_text = data.get("notes", "").strip()

    if not notes_text:
        return jsonify({
            "error": "Please enter your notes."
        }), 400

    try:
        response = generate_gemini_text(
            f"""
            Summarize concisely in simple Markdown.
            Return only: 4-6 short summary bullets, then a "Key Points" heading
            with 3-5 brief bullet points. Do not add commentary or repeat the notes.

            Notes:
            {notes_text}
            """,
            max_output_tokens=700
        )

        return jsonify({
            "summary": response.text
        })

    except Exception as e:
        print("Gemini error:", e)
        if is_503_error(e) or "temporarily unavailable" in str(e).lower():
            return jsonify({
                "error": "Gemini is temporarily unavailable due to high demand. Please try again shortly."
            }), 503
        return jsonify({
            "error": "AI summarization failed. Please try again."
        }), 500

# --- TIMETABLE API ---

@app.route("/api/timetable", methods=["GET"])
def get_timetable():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, day, subject, start_time, end_time, duration
            FROM timetable
            WHERE user_id = %s
            ORDER BY
                CASE day
                    WHEN 'Monday' THEN 1
                    WHEN 'Tuesday' THEN 2
                    WHEN 'Wednesday' THEN 3
                    WHEN 'Thursday' THEN 4
                    WHEN 'Friday' THEN 5
                    WHEN 'Saturday' THEN 6
                    WHEN 'Sunday' THEN 7
                    ELSE 8
                END,
                start_time ASC
            """,
            (user_id,)
        ).fetchall()
    finally:
        conn.close()

    entries = [dict(row) for row in rows]
    return jsonify({"entries": entries}), 200


@app.route("/api/timetable/generate", methods=["GET", "POST"])
def generate_timetable():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status

    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, day, subject, start_time, end_time, duration
            FROM timetable
            WHERE user_id = %s AND user_id IS NOT NULL
            ORDER BY
                CASE day
                    WHEN 'Monday' THEN 1
                    WHEN 'Tuesday' THEN 2
                    WHEN 'Wednesday' THEN 3
                    WHEN 'Thursday' THEN 4
                    WHEN 'Friday' THEN 5
                    WHEN 'Saturday' THEN 6
                    WHEN 'Sunday' THEN 7
                    ELSE 8
                END,
                start_time ASC
            """,
            (user_id,)
        ).fetchall()
    finally:
        conn.close()

    entries = [dict(row) for row in rows]
    return jsonify({"entries": entries}), 200

@app.route("/api/timetable", methods=["POST"])
def add_timetable():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    data = request.get_json(silent=True) or {}
    day = str(data.get("day", "")).strip()
    subject_name = clean_subject_name(str(data.get("subject", "")).strip())
    start_time = str(data.get("start", "")).strip()
    end_time = str(data.get("end", "")).strip()
    time_range = data.get("time", "")
    if (not start_time or not end_time) and " - " in time_range:
        start_time, end_time = [value.strip() for value in time_range.split(" - ", 1)]

    if not day or not subject_name or not start_time or not end_time:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        duration = calculate_duration_hours(start_time, end_time)
    except ValueError:
        return jsonify({"error": "Invalid start or end time."}), 400
    if duration is None:
        return jsonify({"error": "End time must be after start time."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO timetable (user_id, day, subject, start_time, end_time, duration)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (user_id, day, subject_name, start_time, end_time, duration)
        )
        new_id = cursor.fetchone()["id"]
        conn.commit()
    finally:
        conn.close()

    return jsonify({"message": "Saved", "id": new_id}), 201

@app.route("/api/timetable/<int:entry_id>", methods=["DELETE"])
def delete_timetable(entry_id):
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM timetable WHERE id = %s AND user_id = %s",
            (entry_id, user_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Timetable entry not found."}), 404
    finally:
        conn.close()
    return jsonify({"message": "Deleted"}), 200


@app.route("/api/timetable/<int:entry_id>", methods=["PUT"])
def update_timetable(entry_id):
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status

    data = request.get_json(silent=True) or {}
    day = str(data.get("day", "")).strip()
    subject_name = clean_subject_name(str(data.get("subject", "")).strip())
    start_time = str(data.get("start", "")).strip()
    end_time = str(data.get("end", "")).strip()

    if not day or not subject_name or not start_time or not end_time:
        return jsonify({"error": "Missing required fields"}), 400

    try:
        duration = calculate_duration_hours(start_time, end_time)
    except ValueError:
        return jsonify({"error": "Invalid start or end time."}), 400
    if duration is None:
        return jsonify({"error": "End time must be after start time."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            UPDATE timetable
            SET day = %s, subject = %s, start_time = %s, end_time = %s, duration = %s
            WHERE id = %s AND user_id = %s
            """,
            (day, subject_name, start_time, end_time, duration, entry_id, user_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Timetable entry not found."}), 404
    finally:
        conn.close()

    return jsonify({"message": "Updated"}), 200

@app.route("/api/timetable", methods=["DELETE"])
def delete_timetable_by_query():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    data = request.get_json(silent=True) or {}
    entry_id = data.get("id")
    if entry_id is None:
        entry_id = request.args.get("id")
    if entry_id is None:
        return jsonify({"error": "Entry id is required."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM timetable WHERE id = %s AND user_id = %s",
            (int(entry_id), user_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Timetable entry not found."}), 404
    finally:
        conn.close()
    return jsonify({"message": "Deleted"}), 200

# --- SUBJECTS & DEADLINES API ---

@app.route("/api/subjects", methods=["GET"])
def get_subjects():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, subject_name, assignment_or_exam, deadline
            FROM subjects
            WHERE user_id = %s
            ORDER BY deadline ASC
            """,
            (user_id,)
        ).fetchall()
    finally:
        conn.close()

    subjects = [dict(row) for row in rows]
    return jsonify(subjects), 200

@app.route("/api/subjects", methods=["POST"])
def add_subject():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    data = request.get_json(silent=True) or {}
    subject_name = data.get("subject_name", "").strip()
    assignment_or_exam = data.get("assignment_or_exam", "").strip()
    deadline = data.get("deadline", "").strip()

    if not subject_name or not assignment_or_exam or not deadline:
        return jsonify({"error": "All fields are required."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO subjects (user_id, subject_name, assignment_or_exam, deadline)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (user_id, subject_name, assignment_or_exam, deadline)
        )
        new_id = cursor.fetchone()["id"]
        conn.commit()
    finally:
        conn.close()

    return jsonify({
        "message": "Subject added successfully!",
        "id": new_id,
        "subject_name": subject_name,
        "assignment_or_exam": assignment_or_exam,
        "deadline": deadline
    }), 201

@app.route("/api/subjects/<int:subject_id>", methods=["DELETE"])
def delete_subject(subject_id):
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM subjects WHERE id = %s AND user_id = %s",
            (subject_id, user_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Subject not found."}), 404
    finally:
        conn.close()
    return jsonify({"message": "Subject deleted."}), 200

@app.route("/api/subjects", methods=["DELETE"])
def delete_subject_by_query():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    data = request.get_json(silent=True) or {}
    subject_id = data.get("id")
    if subject_id is None:
        subject_id = request.args.get("id")
    if subject_id is None:
        return jsonify({"error": "Subject id is required."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM subjects WHERE id = %s AND user_id = %s",
            (int(subject_id), user_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Subject not found."}), 404
    finally:
        conn.close()
    return jsonify({"message": "Subject deleted."}), 200
# --- QUIZ API ---

# 1. Generate quiz questions using Gemini AI
@app.route("/api/quiz/generate", methods=["POST"])
def generate_quiz():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    if client is None:
        return jsonify({
            "error": "Gemini API key is missing. Check your .env file."
        }), 503

    data = request.get_json(silent=True) or {}
    subject = data.get("subject", "").strip()
    difficulty = data.get("difficulty", "Easy").strip()
    try:
        num_questions = int(data.get("num_questions", 5))
    except (TypeError, ValueError):
        num_questions = 5
    num_questions = 5

    if not subject:
        return jsonify({"error": "Please choose a subject."}), 400

    prompt = f"""
    Create exactly 5 concise multiple-choice questions for "{subject}"
    at "{difficulty}" difficulty.
    Keep each question and option short.
    Return ONLY valid JSON, no markdown or commentary, exactly in this format:
    [
      {{
        "question": "Question text here?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "answer": "Option A"
      }}
    ]
    """

    try:
        response = generate_gemini_text(
            prompt,
            max_output_tokens=1400,
            response_mime_type="application/json"
        )
        raw_text = response.text.strip()
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text, flags=re.I)
        raw_text = re.sub(r"\s*```$", "", raw_text)

        match = re.search(r"\[.*\]", raw_text, flags=re.S)
        questions = json.loads(match.group(0) if match else raw_text)

        if not isinstance(questions, list) or not questions:
            raise ValueError("Gemini returned no quiz questions")

        return jsonify({
            "subject": subject,
            "difficulty": difficulty,
            "questions": questions
        }), 200

    except Exception as e:
        print("Quiz generation error:", e)
        if is_503_error(e) or "temporarily unavailable" in str(e).lower():
            return jsonify({
                "error": "Gemini is temporarily unavailable due to high demand. Please try again shortly."
            }), 503
        return jsonify({
            "error": "Failed to generate quiz. Please try again."
        }), 500


# 2. Save a completed quiz result
@app.route("/api/quiz/results", methods=["POST"])
def save_quiz_result():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    data = request.get_json(silent=True) or {}
    subject = data.get("subject", "").strip()
    difficulty = data.get("difficulty", "").strip()
    score = data.get("score")
    total = data.get("total")

    if not subject or not difficulty or score is None or total is None:
        return jsonify({"error": "Missing required quiz result fields."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO quiz_results (user_id, subject, difficulty, score, total)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (user_id, subject, difficulty, int(score), int(total))
        )
        new_id = cursor.fetchone()["id"]
        conn.commit()
    finally:
        conn.close()

    return jsonify({"message": "Result saved!", "id": new_id}), 201


# 3. Get all past quiz results (for result.html / dashboard)
@app.route("/api/quiz/results", methods=["GET"])
def get_quiz_results():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, subject, difficulty, score, total, created_at
            FROM quiz_results
            WHERE user_id = %s
            ORDER BY id DESC
            """,
            (user_id,)
        ).fetchall()
    finally:
        conn.close()

    return jsonify({"results": [dict(row) for row in rows]}), 200


@app.route("/api/quiz/results/<int:result_id>", methods=["DELETE"])
def delete_quiz_result(result_id):
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status

    conn = get_db_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM quiz_results WHERE id = %s AND user_id = %s",
            (result_id, user_id)
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Quiz result not found."}), 404
    finally:
        conn.close()

    return jsonify({"message": "Result deleted"}), 200

# --- DASHBOARD API ---

@app.route("/api/dashboard/stats", methods=["GET"])
def get_dashboard_stats():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    conn = get_db_connection()
    try:
        study_hours_row = conn.execute(
            "SELECT COALESCE(SUM(duration), 0) AS total FROM timetable WHERE user_id = %s",
            (user_id,)
        ).fetchone()

        upcoming_deadlines_row = conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM subjects
            WHERE user_id = %s
              AND deadline IS NOT NULL
              AND deadline::date >= CURRENT_DATE
            """,
            (user_id,)
        ).fetchone()

        subjects_count_row = conn.execute(
            "SELECT COUNT(*) AS count FROM subjects WHERE user_id = %s",
            (user_id,)
        ).fetchone()

        quizzes_count_row = conn.execute(
            "SELECT COUNT(*) AS count FROM quiz_results WHERE user_id = %s",
            (user_id,)
        ).fetchone()

        activity_rows = conn.execute(
            """
            SELECT 'quiz' AS type, subject AS name, created_at,
                   score::text || '/' || total::text AS detail
            FROM quiz_results
            WHERE user_id = %s AND user_id IS NOT NULL

            UNION ALL

            SELECT 'timetable' AS type, subject AS name, created_at,
                   duration::text || ' hours on ' || day AS detail
            FROM timetable
            WHERE user_id = %s AND user_id IS NOT NULL

            UNION ALL

            SELECT 'subject' AS type, subject_name AS name, created_at,
                   assignment_or_exam AS detail
            FROM subjects
            WHERE user_id = %s AND user_id IS NOT NULL

            ORDER BY created_at DESC
            LIMIT 5
            """,
            (user_id, user_id, user_id)
        ).fetchall()

        deadline_rows = conn.execute(
            """
            SELECT subject_name, deadline
            FROM subjects
            WHERE user_id = %s
              AND user_id IS NOT NULL
              AND deadline IS NOT NULL
              AND deadline::date >= CURRENT_DATE
            ORDER BY deadline::date ASC
            LIMIT 5
            """,
            (user_id,)
        ).fetchall()
    finally:
        conn.close()

    recent_activity = []
    for row in activity_rows:
        activity_type = row["type"]
        name = row["name"]
        detail = row["detail"]
        if activity_type == "quiz":
            text = f"Scored {detail} on {name} quiz"
        elif activity_type == "timetable":
            text = f"Scheduled {name} for {detail}"
        else:
            text = f"Added {name}"
            if detail:
                text += f" — {detail}"
        recent_activity.append(text)

    return jsonify({
        "total_study_hours": round(float(study_hours_row["total"] or 0), 1),
        "upcoming_deadlines_count": int(upcoming_deadlines_row["count"]),
        "quizzes_count": int(quizzes_count_row["count"]),
        "subjects_count": int(subjects_count_row["count"]),
        "recent_activity": recent_activity,
        "upcoming_deadlines": [dict(row) for row in deadline_rows]
    }), 200

# --- RESULT API ---

@app.route("/api/result", methods=["POST"])
def check_result():
    user_id, error_response, status = require_login()
    if error_response:
        return error_response, status
    data = request.get_json(silent=True) or {}
    raw_score = data.get("score")

    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        return jsonify({"error": "Please enter a valid number between 0 and 100."}), 400

    if score < 0 or score > 100:
        return jsonify({"error": "Score must be between 0 and 100."}), 400

    if score >= 90:
        grade, message = "A+", "Excellent work! Keep it up."
    elif score >= 80:
        grade, message = "A", "Great job! You have a strong grasp of the material."
    elif score >= 70:
        grade, message = "B", "Good effort! Review a few weak areas to hit an A."
    elif score >= 60:
        grade, message = "C", "Fair pass. A bit more practice will help a lot."
    elif score >= 50:
        grade, message = "D", "You passed, but consider revisiting the notes and retaking the quiz."
    else:
        grade, message = "F", "Don't give up—review your notes and try again."

    return jsonify({
        "score": score,
        "grade": grade,
        "message": message
    }), 200

if __name__== "__main__":
    create_tables()
    app.run(debug=True)
