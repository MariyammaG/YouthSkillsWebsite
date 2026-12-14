import os
from dotenv import load_dotenv
from flask import Flask, render_template, request, session, redirect
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "change-this-to-a-new-random-secret"
)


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


@app.route("/")
def home():
    return render_template("register.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form["full_name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            return "Passwords do not match!"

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

            return "Registration Successful!"

        except mysql.connector.IntegrityError:
            return "This email is already registered!"

        finally:
            cursor.close()
            db.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT id, full_name, email, password, role FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):
                session["user_name"] = user["full_name"]
                session["user_id"] = user["id"]
                session["role"] = user.get("role") or "student"

                return redirect("/dashboard")

            return "Invalid email or password!"

        finally:
            cursor.close()
            db.close()

    return render_template("login.html")

@app.route("/dashboard")
def dashboard():
    if "user_name" not in session:
        return redirect("/login")

    return render_template(
        "dashboard.html",
        name=session["user_name"]
    )


@app.route("/skills")
def skills():
    if "user_name" not in session:
        return redirect("/login")

    log_activity("Visited Skills")
    return render_template("skills.html")


@app.route("/programming")
def programming():
    if "user_name" not in session:
        return redirect("/login")

    log_activity("Visited Programming")
    return render_template("programming.html")


@app.route("/communication")
def communication():
    if "user_name" not in session:
        return redirect("/login")

    log_activity("Visited Communication")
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

    if request.method == "POST":
        answers = {
            "q1": "a",
            "q2": "b",
            "q3": "b",
            "q4": "c",
            "q5": "a",
            "q6": "a",
            "q7": "b",
            "q8": "b",
            "q9": "a",
            "q10": "b"
        }

        score = 0

        for question, correct_answer in answers.items():
            if request.form.get(question) == correct_answer:
                score += 1

        db = get_db_connection()
        cursor = db.cursor()

        try:
            assessment_type = request.form.get("assessment_type")

            cursor.execute("""
                INSERT INTO quiz_results
                (user_id, score, total_questions, assessment_type)
                VALUES (%s, %s, %s, %s)
            """, (
                session["user_id"],
                score,
                10,
                assessment_type
            ))

            db.commit()

        finally:
            cursor.close()
            db.close()

        log_activity("Completed Skill Assessment")

        return render_template(
            "quiz.html",
            score=score,
            total=10
        )

    return render_template("quiz.html")


if __name__ == "__main__":
    app.run(debug=True)