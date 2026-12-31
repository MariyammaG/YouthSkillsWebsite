import os
from dotenv import load_dotenv
from flask import Flask, render_template, request, session, redirect
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
import hashlib
import hmac
import time
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta
import random

load_dotenv()
MAIL_USERNAME = os.getenv("MAIL_USERNAME")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER")

OTP_EXPIRY = 300  # 5 minutes

app = Flask(__name__)

app.secret_key = os.environ[
    "FLASK_SECRET_KEY"]


def get_db_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST"),
        port=int(os.environ.get("DB_PORT", "4000")),
        user=os.environ.get("DB_USER"),
        password=os.environ.get("DB_PASSWORD"),
        database=os.environ.get("DB_NAME", "youth_skills_db"),
        ssl_ca=os.path.join(os.path.dirname(__file__), "ca.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True
    )

def log_activity(activity_name):
    if "user_id" not in session:
        return

    db = get_db_connection()
    cursor = db.cursor()

    try:
        query = """
            INSERT INTO activity_logs (user_id, activity_name)
            VALUES (%s, %s)
        """
        cursor.execute(query, (session["user_id"], activity_name))
        db.commit()

    finally:
        cursor.close()
        db.close()

def send_otp_email(receiver_email, otp):
    msg = EmailMessage()

    msg["Subject"] = "YouthSkills - Password Reset OTP"
    msg["From"] = MAIL_DEFAULT_SENDER
    msg["To"] = receiver_email

    msg.set_content(f"""
Hello,

Your YouthSkills password reset OTP is: {otp}

This OTP is valid for 5 minutes.

Thank you,
YouthSkills Team
""")

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(MAIL_USERNAME, MAIL_PASSWORD)
        server.send_message(msg)

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form["full_name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            return render_template(
                "register.html",
                error="Passwords do not match!"
            )

        hashed_password = generate_password_hash(password)

        db = get_db_connection()
        cursor = db.cursor()

        try:
            query = """
                INSERT INTO users (full_name, email, password)
                VALUES (%s, %s, %s)
            """
            cursor.execute(query, (full_name, email, hashed_password))
            db.commit()

            return render_template(
                "register.html",
                success="Registration Successful! You can now Login."
            )

        except mysql.connector.IntegrityError:
            return render_template(
                "register.html",
                error="This email is already registered!"
            )

        finally:
            cursor.close()
            db.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip()
        password = request.form["password"]

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute(
                """SELECT id, full_name, email, password, role
                   FROM users WHERE email = %s""",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):
                session["user_name"] = user["full_name"]
                session["user_id"] = user["id"]
                session["role"] = user.get("role") or "student"

                return redirect("/dashboard")

            return render_template(
                "login.html",
                error="Invalid email or password. Please try again!"
            )

        finally:
            cursor.close()
            db.close()

    return render_template("login.html")

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    return render_template(
        "dashboard.html",
        user_name=session.get("user_name", "Student")
    )

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form["email"].strip()

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT id FROM users WHERE email = %s",
                (email,)
            )
            user = cursor.fetchone()

            if not user:
                return render_template(
                    "forgot_password.html",
                    error="If this email is registered, an OTP will be sent."
                )

            otp = str(secrets.randbelow(900000) + 100000)

            otp_hash = hashlib.sha256(
                otp.encode()
            ).hexdigest()

            expiry = datetime.now() + timedelta(minutes=5)

            cursor.execute(
                "DELETE FROM password_reset_otps WHERE email = %s",
                (email,)
            )

            cursor.execute(
                """INSERT INTO password_reset_otps
                   (email, otp_hash, expires_at, attempts)
                   VALUES (%s, %s, %s, 0)""",
                (email, otp_hash, expiry)
            )
            db.commit()

            session.pop("reset_otp_verified", None)
            session["reset_email"] = email

            try:
                send_otp_email(email, otp)
            except Exception as e:
                print("OTP EMAIL ERROR:", repr(e))

                cursor.execute(
                    "DELETE FROM password_reset_otps WHERE email = %s",
                    (email,)
                )
                db.commit()

                session.pop("reset_email", None)

                return render_template(
                    "forgot_password.html",
                    error="Unable to send OTP. Please try again."
                )

            return redirect("/verify-otp")

        finally:
            cursor.close()
            db.close()

    return render_template("forgot_password.html")

@app.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    if "reset_email" not in session:
        return redirect("/forgot-password")

    if request.method == "POST":
        entered_otp = request.form["otp"].strip()
        email = session["reset_email"]

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute(
                """SELECT otp_hash, expires_at, attempts
                   FROM password_reset_otps
                   WHERE email = %s""",
                (email,)
            )
            otp_record = cursor.fetchone()

            if not otp_record:
                session.pop("reset_email", None)
                return render_template(
                    "verify_otp.html",
                    error="OTP not found. Please request a new OTP."
                )

            if datetime.now() > otp_record["expires_at"]:
                cursor.execute(
                    "DELETE FROM password_reset_otps WHERE email = %s",
                    (email,)
                )
                db.commit()
                session.pop("reset_email", None)

                return render_template(
                    "verify_otp.html",
                    error="OTP expired. Please request a new OTP."
                )

            if otp_record["attempts"] >= 5:
                cursor.execute(
                    "DELETE FROM password_reset_otps WHERE email = %s",
                    (email,)
                )
                db.commit()
                session.pop("reset_email", None)

                return render_template(
                    "verify_otp.html",
                    error="Too many attempts. Please request a new OTP."
                )

            cursor.execute(
                """UPDATE password_reset_otps
                   SET attempts = attempts + 1
                   WHERE email = %s""",
                (email,)
            )
            db.commit()

            entered_hash = hashlib.sha256(
                entered_otp.encode()
            ).hexdigest()

            if hmac.compare_digest(
                entered_hash,
                otp_record["otp_hash"]
            ):
                session["reset_otp_verified"] = True
                return redirect("/reset-password")

            return render_template(
                "verify_otp.html",
                error="Incorrect OTP. Please try again."
            )

        finally:
            cursor.close()
            db.close()

    return render_template("verify_otp.html")

@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    if not session.get("reset_otp_verified") or not session.get("reset_email"):
        return redirect("/forgot-password")

    if request.method == "POST":
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            return render_template(
                "reset_password.html",
                error="Passwords do not match!"
            )

        email = session["reset_email"]
        hashed_password = generate_password_hash(password)

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                "UPDATE users SET password = %s WHERE email = %s",
                (hashed_password, email)
            )

            if cursor.rowcount != 1:
                db.rollback()
                return render_template(
                    "reset_password.html",
                    error="Unable to update password. Please try again."
                )

            cursor.execute(
                "DELETE FROM password_reset_otps WHERE email = %s",
                (email,)
            )

            db.commit()

            session.pop("reset_email", None)
            session.pop("reset_otp_verified", None)

            return render_template(
                "reset_password.html",
                success="Password changed successfully! Please login."
            )

        finally:
            cursor.close()
            db.close()

    return render_template("reset_password.html")

@app.route("/skills")
def skills():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("skills.html")

@app.route("/programming")
def programming():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("programming.html")
    
@app.route("/communication")
def communication():
    if "user_id" not in session:
        return redirect("/login")
    return render_template("communication.html")

@app.route("/speaking")
def speaking():
    if "user_id" not in session:
        return redirect("/login")

    log_activity("Speaking Skills")
    return render_template("speaking.html")


@app.route("/writing")
def writing():
    if "user_id" not in session:
        return redirect("/login")

    log_activity("Writing Skills")
    return render_template("writing.html")


@app.route("/presentation")
def presentation():
    if "user_id" not in session:
        return redirect("/login")

    log_activity("Presentation Skills")
    return render_template("presentation.html")


@app.route("/interview")
def interview():
    if "user_id" not in session:
        return redirect("/login")

    log_activity("Interview Skills")
    return render_template("interview.html")


@app.route("/digital")
def digital():
    if "user_name" not in session:
        return redirect("/login")

    log_activity("Visited Digital Skills")
    return render_template("digital.html")


@app.route("/internships")
def internships():
    if "user_name" not in session:
        return redirect("/login")

    log_activity("Visited Internships")
    return render_template("internships.html")


@app.route("/resume")
def resume():
    if "user_name" not in session:
        return redirect("/login")

    log_activity("Visited Resume")
    return render_template("resume.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/admin")
def admin():
    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") != "admin":
        return redirect("/dashboard")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        # Total students
        cursor.execute("SELECT COUNT(*) AS total FROM users")
        student_count = cursor.fetchone()["total"]

        # Total activities
        cursor.execute("SELECT COUNT(*) AS total FROM activity_logs")
        activity_count = cursor.fetchone()["total"]

        # Active students
        cursor.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM activity_logs
        """)
        participation_count = cursor.fetchone()["total"]

        # Quiz assessment statistics
        cursor.execute("SELECT COUNT(*) AS total FROM quiz_results")
        quiz_count = cursor.fetchone()["total"]

        cursor.execute("SELECT AVG(score) AS average FROM quiz_results")
        average_score = cursor.fetchone()["average"]

        if average_score is None:
            average_score = 0

        # Recent student activities
        cursor.execute("""
            SELECT user_id, activity_name, activity_date
            FROM activity_logs
            ORDER BY activity_date DESC
            LIMIT 20
        """)
        activities = cursor.fetchall()

        # Most visited learning areas
        cursor.execute("""
            SELECT
                activity_name,
                COUNT(*) AS total_visits
            FROM activity_logs
            GROUP BY activity_name
            ORDER BY total_visits DESC
        """)
        popular_activities = cursor.fetchall()

        # Student participation report
        cursor.execute("""
            SELECT
                users.full_name,
                COUNT(DISTINCT activity_logs.id) AS total_activities,
                COUNT(DISTINCT activity_logs.activity_name) AS sections_visited,
                (
                    SELECT COUNT(*)
                    FROM quiz_results
                    WHERE quiz_results.user_id = users.id
                ) AS assessments_completed
            FROM users
            LEFT JOIN activity_logs
                ON users.id = activity_logs.user_id
            WHERE users.role = 'student'
            GROUP BY users.id, users.full_name
            ORDER BY total_activities DESC
        """)
        participation_report = cursor.fetchall()

        # Student-wise quiz results
        cursor.execute("""
            SELECT
                users.full_name,
                quiz_results.score,
                quiz_results.total_questions,
                quiz_results.assessment_type,
                quiz_results.attempted_at
            FROM quiz_results
            JOIN users ON quiz_results.user_id = users.id
            WHERE users.role = 'student'
            ORDER BY quiz_results.attempted_at DESC
            LIMIT 20
        """)
        quiz_results = cursor.fetchall()

        # Individual student progress report
        cursor.execute("""
            SELECT
                users.full_name,
                quiz_results.assessment_type,
                quiz_results.score,
                quiz_results.total_questions,
                quiz_results.attempted_at
            FROM quiz_results
            JOIN users ON quiz_results.user_id = users.id
            WHERE users.role = 'student'
            ORDER BY users.full_name,
                     quiz_results.attempted_at ASC
        """)
        student_progress = cursor.fetchall()

        # Pre-test and post-test comparison
        cursor.execute("""
            SELECT
                users.full_name,

                MAX(CASE
                    WHEN quiz_results.assessment_type = 'pre-test'
                    THEN quiz_results.score
                END) AS pre_score,

                MAX(CASE
                    WHEN quiz_results.assessment_type = 'post-test'
                    THEN quiz_results.score
                END) AS post_score,

                (
                    MAX(CASE
                        WHEN quiz_results.assessment_type = 'post-test'
                        THEN quiz_results.score
                    END)
                    -
                    MAX(CASE
                        WHEN quiz_results.assessment_type = 'pre-test'
                        THEN quiz_results.score
                    END)
                ) AS improvement

            FROM quiz_results
            JOIN users ON users.id = quiz_results.user_id
            WHERE users.role = 'student'
            GROUP BY users.id, users.full_name
        """)

        score_comparison = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin.html",
        student_count=student_count,
        activity_count=activity_count,
        participation_count=participation_count,
        quiz_count=quiz_count,
        average_score=round(float(average_score), 2),
        quiz_results=quiz_results,
        score_comparison=score_comparison,
        activities=activities,
        popular_activities=popular_activities,
        participation_report=participation_report,
        student_progress=student_progress
    )


@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    if "user_id" not in session:
        return redirect("/login")

    topics = [
        "C Programming",
        "Python",
        "Java",
        "HTML & CSS",
        "Computer Basics",
        "Communication Skills"
    ]

    if request.method == "POST":

        # Start a new quiz
        if request.form.get("action") == "start":

            assessment_type = request.form.get("assessment_type")

            db = get_db_connection()
            cursor = db.cursor(dictionary=True)

            try:
                if assessment_type == "topic-wise":
                    topic = request.form.get("topic")

                    if topic not in topics:
                        return render_template("quiz.html", topics=topics)

                    cursor.execute("""
                        SELECT id, topic, question,
                               option_a, option_b,
                               option_c, option_d
                        FROM quiz_questions
                        WHERE topic = %s
                        ORDER BY RAND()
                        LIMIT 20
                    """, (topic,))

                elif assessment_type == "mixed":
                    cursor.execute("""
                        SELECT id, topic, question,
                               option_a, option_b,
                               option_c, option_d
                        FROM quiz_questions
                        ORDER BY RAND()
                        LIMIT 20
                    """)

                else:
                    return render_template("quiz.html", topics=topics)

                questions = cursor.fetchall()

            finally:
                cursor.close()
                db.close()

            if len(questions) != 20:
                return "Not enough questions available."

            session["quiz_question_ids"] = [
                q["id"] for q in questions
            ]
            session["assessment_type"] = assessment_type

            if assessment_type == "topic-wise":
                session["selected_topic"] = topic

            return render_template(
                "quiz.html",
                topics=topics,
                questions=questions,
                quiz_started=True
            )

        # Submit quiz
        elif request.form.get("action") == "submit":

            question_ids = session.get("quiz_question_ids")

            if not question_ids:
                return redirect("/quiz")

            db = get_db_connection()
            cursor = db.cursor(dictionary=True)

            try:
                placeholders = ",".join(["%s"] * len(question_ids))

                cursor.execute(
                    f"""
                    SELECT id, topic, correct_answer, explanation
                    FROM quiz_questions
                    WHERE id IN ({placeholders})
                    """,
                    tuple(question_ids)
                )

                answer_rows = cursor.fetchall()

                answer_key = {
                    row["id"]: row for row in answer_rows
                }

                score = 0
                wrong_topics = set()

                for qid in question_ids:
                    correct = answer_key.get(qid)

                    if not correct:
                        continue

                    selected = request.form.get(f"q_{qid}", "").lower()
                    actual = correct["correct_answer"].strip().lower()

                    if selected == actual:
                        score += 1
                    else:
                        wrong_topics.add(correct["topic"])

                assessment_type = session.get(
                    "assessment_type", "mixed"
                )

                if assessment_type == "topic-wise":
                    assessment_type = (
                        "topic-wise: " +
                        session.get("selected_topic", "")
                    )

                cursor.execute("""
                    INSERT INTO quiz_results
                    (user_id, score, total_questions, assessment_type)
                    VALUES (%s, %s, %s, %s)
                """, (
                    session["user_id"],
                    score,
                    20,
                    assessment_type
                ))

                db.commit()

            finally:
                cursor.close()
                db.close()

            session.pop("quiz_question_ids", None)
            session.pop("assessment_type", None)
            session.pop("selected_topic", None)

            log_activity("Completed Skill Assessment")

            return render_template(
                "quiz.html",
                topics=topics,
                score=score,
                total=20,
                wrong_topics=list(wrong_topics),
                completed=True
            )

    return render_template("quiz.html", topics=topics)


if __name__ == "__main__":
    app.run(debug=True)