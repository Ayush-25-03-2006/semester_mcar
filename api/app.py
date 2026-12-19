
import os
import traceback
from pathlib import Path
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)

# ==========================================
# 1. PROJECT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from project root (local development)
load_dotenv(BASE_DIR / ".env")

# Import after loading environment variables
from database import get_supabase

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
    static_url_path="/static"
)

app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("SECRET_KEY environment variable is missing!")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("VERCEL") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24
)

# ==========================================
# 2. AUTHENTICATED SUPABASE CLIENT
# ==========================================

def get_user_supabase():

    access_token = session.get("access_token")
    refresh_token = session.get("refresh_token")

    if not access_token or not refresh_token:
        raise PermissionError("Please login again.")

    # Create a separate client for this request
    supabase = get_supabase()

    # Set this user's authentication session
    auth_response = supabase.auth.set_session(
        access_token,
        refresh_token
    )

    # Save refreshed tokens if returned
    if auth_response and auth_response.session:
        session["access_token"] = (
            auth_response.session.access_token
        )
        session["refresh_token"] = (
            auth_response.session.refresh_token
        )

    return supabase


# ==========================================
# 3. LOGIN REQUIRED DECORATOR
# ==========================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("access_token"):
            flash("Please login first!", "warning")
            return redirect(url_for("login"))

        try:
            supabase = get_user_supabase()

            response = supabase.auth.get_user(
                session["access_token"]
            )

            if not response.user:
                session.clear()
                return redirect(url_for("login"))

            session["user_id"] = str(response.user.id)

        except Exception as error:

            print("Authentication Error:", repr(error))
            traceback.print_exc()

            session.clear()
            flash("Session expired. Please login again.", "warning")

            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# 4. HOME
# ==========================================

@app.route("/")
def home():

    if session.get("access_token"):
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# ==========================================
# 5. REGISTER
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        semester = request.form.get("semester", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not semester:
            flash("Please fill all required fields!", "danger")
            return redirect(url_for("register"))

        if not semester.isdigit() or int(semester) not in range(1, 5):
            flash("Please select a valid semester!", "danger")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters!", "danger")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match!", "danger")
            return redirect(url_for("register"))

        try:

            supabase = get_supabase()

            response = supabase.auth.sign_up({
                "email": email,
                "password": password,
                "options": {
                    "data": {
                        "full_name": name,
                        "semester": int(semester)
                    }
                }
            })

            if response.user:

                flash(
                    "Registration successful! Please verify your email if required, then login.",
                    "success"
                )

                return redirect(url_for("login"))

            flash("Registration could not be completed.", "danger")

        except Exception as error:

            print("Registration Error:", repr(error))
            traceback.print_exc()

            flash(
                "Registration failed. Please check your details.",
                "danger"
            )

        return redirect(url_for("register"))

    return render_template("register.html")


# ==========================================
# 6. LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter email and password!", "danger")
            return redirect(url_for("login"))

        try:

            supabase = get_supabase()

            response = supabase.auth.sign_in_with_password({
                "email": email,
                "password": password
            })

            if response.user and response.session:

                session.clear()

                session["access_token"] = (
                    response.session.access_token
                )

                session["refresh_token"] = (
                    response.session.refresh_token
                )

                session["user_id"] = str(response.user.id)

                session.permanent = True

                flash("Login successful!", "success")

                return redirect(url_for("dashboard"))

            flash("Login failed. Please try again.", "danger")

        except Exception as error:

            print("Login Error:", repr(error))
            traceback.print_exc()

            flash(
                "Login failed. Check your credentials and email verification.",
                "danger"
            )

        return redirect(url_for("login"))

    return render_template("login.html")


# ==========================================
# 7. DASHBOARD
# ==========================================

@app.route("/dashboard")
@login_required
def dashboard():

    try:

        supabase = get_user_supabase()

        # Attach the authenticated user's JWT to PostgREST
        supabase.postgrest.auth(session["access_token"])

        response = (
            supabase.table("profiles")
            .select("*")
            .eq("id", session["user_id"])
            .maybe_single()
            .execute()
        )

        student = response.data

        if not student:
            return "Student profile not found.", 404

        return render_template(
            "dashboard.html",
            student=student
        )

    except Exception as error:

        print("Dashboard Error:", repr(error))
        traceback.print_exc()

        return "Dashboard Error: " + str(error), 500


# ==========================================
# 8. LOGOUT
# ==========================================

@app.route("/logout")
def logout():

    session.clear()

    flash("You have logged out successfully!", "success")

    return redirect(url_for("login"))


# ==========================================
# 9. SUBJECT ROUTES
# ==========================================

@app.route("/computer-networks")
@login_required
def computer_networks():
    return render_template("ComputerNetwork.html")


@app.route("/AI")
@login_required
def AI():
    return render_template("AI.html")


@app.route("/SE")
@login_required
def SE():
    return render_template("SE.html")


@app.route("/DAA")
@login_required
def DAA():
    return render_template("DAA.html")


@app.route("/OOPSJ")
@login_required
def OOPSJ():
    return render_template("OOPSJ.html")


@app.route("/subject")
@login_required
def Subject():
    return render_template("Subject.html")


# ==========================================
# 10. ERROR HANDLERS
# ==========================================

@app.errorhandler(404)
def page_not_found(error):
    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_server_error(error):
    print("Internal Server Error:", repr(error))
    traceback.print_exc()
    return "Internal Server Error", 500


# ==========================================
# 11. LOCAL DEVELOPMENT
# ==========================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
