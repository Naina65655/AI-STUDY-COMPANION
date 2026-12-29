import os
import json
import re
from pathlib import Path
from flask import (
    Flask, request, jsonify, render_template,
    redirect, url_for, session, flash
)
from dotenv import load_dotenv
from google import genai
from werkzeug.security import check_password_hash
from database import create_tables, get_db_connection
from auth import auth

# Project folder
BASE_DIR = Path(__file__).resolve().parent.parent

# Load API key from main project folder
load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("GEMINI_API_KEY")

# Initialize Gemini only when API key exists
client = genai.Client(api_key=api_key) if api_key else None

# Flask application
app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)

app.secret_key = os.getenv("SECRET_KEY", "temporary-development-key")

app.register_blueprint(auth)

create_tables()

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
            "SELECT id, fullname, email, password FROM users WHERE email = ?",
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
    return render_template("timetable.html")

# Dashboard
@app.route("/dashboard")
@app.route("/dashboard.html")
def dashboard():
    return render_template("dashboard.html")

# Subjects & Deadlines
@app.route("/subject")
@app.route("/subject.html")
def subject():
    return render_template("subject.html")

# Notes
@app.route("/notes")
@app.route("/notes.html")
def notes():
    return render_template("notes.html")

# Quiz
@app.route("/quiz")
@app.route("/quiz.html")
def quiz():
    return render_template("quiz.html")

# Result
@app.route("/result")
@app.route("/result.html")
def result():
    return render_template("result.html")

# Gemini AI summarization
@app.route("/summarize", methods=["POST"])
def summarize():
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
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=f"""
            Summarize these study notes in simple English.
            Also identify the most important information.

            Notes:
            {notes_text}
            """
        )

        return jsonify({
            "summary": response.text
        })

    except Exception as e:
        print("Gemini error:", e)
        return jsonify({
            "error": "AI summarization failed. Please try again."
        }), 500

# --- TIMETABLE API ---

@app.route("/api/timetable", methods=["GET"])
def get_timetable():
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, day, subject, start_time, end_time, duration FROM timetable"
    ).fetchall()
    conn.close()

    entries = [dict(row) for row in rows]
    return jsonify({"entries": entries}), 200

@app.route("/api/timetable", methods=["POST"])
def add_timetable():
    data = request.get_json(silent=True) or {}
    day = data.get("day", "").strip()
    subject_name = data.get("subject", "").strip()
    start_time = data.get("start", "").strip()
    end_time = data.get("end", "").strip()
    time_range = data.get("time", "")
    if (not start_time or not end_time) and " - " in time_range:
        start_time, end_time = [value.strip() for value in time_range.split(" - ", 1)]
    duration = str(data.get("duration", "")).strip()

    if not day or not subject_name or not start_time or not end_time:
        return jsonify({"error": "Missing required fields"}), 400

    conn = get_db_connection()
    cursor = conn.execute(
        "INSERT INTO timetable (day, subject, start_time, end_time, duration) VALUES (?, ?, ?, ?, ?)",
        (day, subject_name, start_time, end_time, duration)
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    return jsonify({"message": "Saved", "id": new_id}), 201

@app.route("/api/timetable/<int:entry_id>", methods=["DELETE"])
def delete_timetable(entry_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM timetable WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Deleted"}), 200

@app.route("/api/timetable", methods=["DELETE"])
def delete_timetable_by_query():
    data = request.get_json(silent=True) or {}
    entry_id = data.get("id")
    if entry_id is None:
        entry_id = request.args.get("id")
    if entry_id is None:
        return jsonify({"error": "Entry id is required."}), 400

    conn = get_db_connection()
    conn.execute("DELETE FROM timetable WHERE id = ?", (int(entry_id),))
    conn.commit()
    conn.close()
    return jsonify({"message": "Deleted"}), 200

# --- SUBJECTS & DEADLINES API ---

@app.route("/api/subjects", methods=["GET"])
def get_subjects():
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, subject_name, assignment_or_exam, deadline FROM subjects ORDER BY deadline ASC"
    ).fetchall()
    conn.close()

    subjects = [dict(row) for row in rows]
    return jsonify(subjects), 200

@app.route("/api/subjects", methods=["POST"])
def add_subject():
    data = request.get_json(silent=True) or {}
    subject_name = data.get("subject_name", "").strip()
    assignment_or_exam = data.get("assignment_or_exam", "").strip()
    deadline = data.get("deadline", "").strip()

    if not subject_name or not assignment_or_exam or not deadline:
        return jsonify({"error": "All fields are required."}), 400

    conn = get_db_connection()
    cursor = conn.execute(
        """
        INSERT INTO subjects (subject_name, assignment_or_exam, deadline)
        VALUES (?, ?, ?)
        """,
        (subject_name, assignment_or_exam, deadline)
    )
    conn.commit()
    new_id = cursor.lastrowid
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
    conn = get_db_connection()
    conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Subject deleted."}), 200

@app.route("/api/subjects", methods=["DELETE"])
def delete_subject_by_query():
    data = request.get_json(silent=True) or {}
    subject_id = data.get("id")
    if subject_id is None:
        subject_id = request.args.get("id")
    if subject_id is None:
        return jsonify({"error": "Subject id is required."}), 400

    conn = get_db_connection()
    conn.execute("DELETE FROM subjects WHERE id = ?", (int(subject_id),))
    conn.commit()
    conn.close()
    return jsonify({"message": "Subject deleted."}), 200
# --- QUIZ API ---

# 1. Generate quiz questions using Gemini AI
@app.route("/api/quiz/generate", methods=["POST"])
def generate_quiz():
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
    num_questions = max(1, min(num_questions, 20))

    if not subject:
        return jsonify({"error": "Please choose a subject."}), 400

    prompt = f"""
    Create {num_questions} multiple-choice quiz questions on the subject "{subject}"
    at a "{difficulty}" difficulty level.

    Return ONLY valid JSON (no markdown, no backticks, no extra text) in this exact format:
    [
      {{
        "question": "Question text here?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "answer": "Option A"
      }}
    ]
    """

    try:
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=prompt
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
        return jsonify({
            "error": "Failed to generate quiz. Please try again."
        }), 500


# 2. Save a completed quiz result
@app.route("/api/quiz/results", methods=["POST"])
def save_quiz_result():
    data = request.get_json(silent=True) or {}
    subject = data.get("subject", "").strip()
    difficulty = data.get("difficulty", "").strip()
    score = data.get("score")
    total = data.get("total")

    if not subject or not difficulty or score is None or total is None:
        return jsonify({"error": "Missing required quiz result fields."}), 400

    conn = get_db_connection()
    cursor = conn.execute(
        """
        INSERT INTO quiz_results (subject, difficulty, score, total)
        VALUES (?, ?, ?, ?)
        """,
        (subject, difficulty, int(score), int(total))
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    return jsonify({"message": "Result saved!", "id": new_id}), 201


# 3. Get all past quiz results (for result.html / dashboard)
@app.route("/api/quiz/results", methods=["GET"])
def get_quiz_results():
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, subject, difficulty, score, total, created_at FROM quiz_results ORDER BY id DESC"
    ).fetchall()
    conn.close()

    return jsonify({"results": [dict(row) for row in rows]}), 200

# --- DASHBOARD API ---

@app.route("/api/dashboard/stats", methods=["GET"])
def get_dashboard_stats():
    conn = get_db_connection()

    scheduled_hours_row = conn.execute(
        "SELECT COALESCE(SUM(duration), 0) AS total FROM timetable"
    ).fetchone()
    scheduled_hours = round(float(scheduled_hours_row["total"] or 0), 1)

    subject_count = conn.execute(
        "SELECT COUNT(*) AS count FROM subjects"
    ).fetchone()["count"]
    quiz_count = conn.execute(
        "SELECT COUNT(*) AS count FROM quiz_results"
    ).fetchone()["count"]

    timetable_rows = conn.execute(
        "SELECT id, subject, duration, day FROM timetable ORDER BY id DESC LIMIT 5"
    ).fetchall()
    quiz_rows = conn.execute(
        "SELECT id, subject, score, total, created_at FROM quiz_results ORDER BY id DESC LIMIT 5"
    ).fetchall()

    recent_activity = []
    timetable_activity = [
        {
            "id": row["id"],
            "sort_id": row["id"],
            "text": f"Scheduled {row['subject']} ({row['duration']} hrs) on {row['day']}",
            "type": "timetable"
        }
        for row in timetable_rows
    ]
    quiz_activity = [
        {
            "id": row["id"],
            "sort_id": row["id"],
            "text": f"Completed {row['subject']} quiz ({row['score']}/{row['total']})",
            "type": "quiz"
        }
        for row in quiz_rows
    ]
    recent_activity = [
        item["text"]
        for item in sorted(
            timetable_activity + quiz_activity,
            key=lambda item: item["sort_id"],
            reverse=True
        )[:5]
    ]

    deadline_rows = conn.execute(
        """
        SELECT subject_name, assignment_or_exam, deadline
        FROM subjects
        ORDER BY deadline ASC
        LIMIT 5
        """
    ).fetchall()
    conn.close()

    return jsonify({
        "scheduled_hours": scheduled_hours,
        "upcoming_deadlines": subject_count,
        "available_quizzes": quiz_count,
        "added_subjects": subject_count,
        "recent_activity": recent_activity,
        "upcoming_deadlines_list": [dict(row) for row in deadline_rows]
    }), 200

# --- RESULT API ---

@app.route("/api/result", methods=["POST"])
def check_result():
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
