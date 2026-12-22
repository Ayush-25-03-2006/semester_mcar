import uuid
from urllib.parse import urlparse
from werkzeug.utils import secure_filename
from flask import send_file, abort
from io import BytesIO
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

app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024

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

        # Attach authenticated user's JWT to PostgREST
        supabase.postgrest.auth(session["access_token"])

        # Fetch student profile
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

        # Get total uploaded study materials
        materials_response = (
            supabase.table("community_materials")
            .select("id", count="exact")
            .execute()
        )

        total_materials = materials_response.count or 0

        # Render dashboard
        return render_template(
            "dashboard.html",
            student=student,
            total_materials=total_materials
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


# ==========================================================
# SHARED STUDY MATERIALS
# ==========================================================

BUCKET_NAME = "study_materials"

ALLOWED_SUBJECTS = [
    "Computer Networks",
    "Artificial Intelligence",
    "Software Engineering",
    "Design and Analysis of Algorithms",
    "Object Oriented Programming",
    "Java",
    "Other"
]


# ----------------------------------------------------------
# View all shared materials
# ----------------------------------------------------------

@app.route("/all-materials")
@login_required
def all_materials():
    try:
        supabase = get_user_supabase()

        response = (
            supabase.table("community_materials")
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )

        materials = response.data or []

        # Get unique contributor IDs
        user_ids = list(set(
            material["uploaded_by"]
            for material in materials
        ))

        contributors = {}

        if user_ids:
            profile_response = (
                supabase.table("profiles")
                .select("id, full_name")
                .in_("id", user_ids)
                .execute()
            )

            contributors = {
                user["id"]: user["full_name"]
                for user in (profile_response.data or [])
            }

        # Attach contributor name to each material
        for material in materials:
            material["contributor_name"] = contributors.get(
                material["uploaded_by"],
                "Unknown Contributor"
            )

        return render_template(
            "all_materials.html",
            materials=materials,
            subjects=ALLOWED_SUBJECTS
        )

    except Exception as error:
        app.logger.exception("Community materials error")
        return f"Unable to load materials: {str(error)}", 500


# ----------------------------------------------------------
# Add a PDF or external study link
# ----------------------------------------------------------

@app.route("/materials/add", methods=["POST"])
@login_required
def add_material():

    supabase = get_user_supabase()

    title = request.form.get("title", "").strip()
    subject = request.form.get("subject", "").strip()
    description = request.form.get("description", "").strip()
    material_type = request.form.get("material_type", "").strip()

    if not title or len(title) > 200:
        flash("Enter a valid title (maximum 200 characters).", "danger")
        return redirect(url_for("all_materials"))

    if subject not in ALLOWED_SUBJECTS:
        flash("Please select a valid subject.", "danger")
        return redirect(url_for("all_materials"))

    if len(description) > 2000:
        flash("Description is too long.", "danger")
        return redirect(url_for("all_materials"))

    user_id = session.get("user_id")

    if not user_id:
        flash("Please login again.", "warning")
        return redirect(url_for("login"))

    # ------------------------------------------------------
    # PDF UPLOAD
    # ------------------------------------------------------

    if material_type == "pdf":

        uploaded_file = request.files.get("file")

        if not uploaded_file or not uploaded_file.filename:
            flash("Please select a PDF file.", "warning")
            return redirect(url_for("all_materials"))

        filename = secure_filename(uploaded_file.filename)

        if not filename.lower().endswith(".pdf"):
            flash("Only PDF files are allowed.", "danger")
            return redirect(url_for("all_materials"))

        file_bytes = uploaded_file.read()

        if not file_bytes or not file_bytes.startswith(b"%PDF-"):
            flash("The uploaded file is not a valid PDF.", "danger")
            return redirect(url_for("all_materials"))

        if len(file_bytes) > 15 * 1024 * 1024:
            flash("Maximum PDF size is 15 MB.", "danger")
            return redirect(url_for("all_materials"))

        # Map subjects to their designated folders
        SUBJECT_FOLDERS = {
            "Computer Networks": "MC4102",
            "Design And Analysis Of Algorithms": "MC4104",
            "Object Oriented Programming in Java": "MC4106",
            "Software Engineering": "MC4108",
            "Artificial Intelligence": "MC4112"
        }

        subject_folder = SUBJECT_FOLDERS.get(subject)

        if not subject_folder:
            flash("Invalid subject selected.", "danger")
            return redirect(url_for("all_materials"))

        storage_path = (
            f"{subject_folder}/{user_id}/"
            f"{uuid.uuid4().hex}_{filename}"
        )

        try:

            # Upload PDF to private Supabase Storage.
            supabase.storage.from_(BUCKET_NAME).upload(
                path=storage_path,
                file=file_bytes,
                file_options={
                    "content-type": "application/pdf"
                }
            )

            # Save PDF information in database.
            supabase.table("community_materials").insert({
                "title": title,
                "subject": subject,
                "description": description,
                "material_type": "pdf",
                "file_path": storage_path,
                "external_url": None,
                "uploaded_by": user_id
            }).execute()

            flash("PDF shared successfully with all students!", "success")

        except Exception as error:

            # Remove uploaded object if database insertion fails.
            try:
                supabase.storage.from_(BUCKET_NAME).remove(
                    [storage_path]
                )
            except Exception:
                app.logger.exception("Storage cleanup failed")

            app.logger.exception("PDF upload error: %r", error)
            flash("PDF upload failed. Please try again.", "danger")

        return redirect(url_for("all_materials"))

    # ------------------------------------------------------
    # EXTERNAL LINK
    # ------------------------------------------------------

    elif material_type == "link":

        external_url = request.form.get("external_url", "").strip()

        parsed_url = urlparse(external_url)

        if (
            not external_url
            or len(external_url) > 2048
            or parsed_url.scheme not in ("http", "https")
            or not parsed_url.netloc
            or not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
        ):
            flash("Please enter a valid HTTP or HTTPS link.", "danger")
            return redirect(url_for("all_materials"))

        try:

            supabase.table("community_materials").insert({
                "title": title,
                "subject": subject,
                "description": description,
                "material_type": "link",
                "file_path": None,
                "external_url": external_url,
                "uploaded_by": user_id
            }).execute()

            flash("Study link shared successfully!", "success")

        except Exception as error:

            app.logger.exception("Link submission error: %r", error)
            flash("Unable to share the link. Please try again.", "danger")

        return redirect(url_for("all_materials"))

    else:

        flash("Invalid material type.", "danger")
        return redirect(url_for("all_materials"))


# ----------------------------------------------------------
# Download uploaded PDF
# ----------------------------------------------------------

@app.route("/materials/download/<int:material_id>")
@login_required
def download_material(material_id):

    try:

        supabase = get_user_supabase()

        response = (
            supabase.table("community_materials")
            .select("title, material_type, file_path")
            .eq("id", material_id)
            .eq("material_type", "pdf")
            .limit(1)
            .execute()
        )

        rows = response.data or []

        if not rows:
            abort(404)

        material = rows[0]

        pdf_data = (
            supabase.storage
            .from_(BUCKET_NAME)
            .download(material["file_path"])
        )

        if not pdf_data:
            abort(404)

        return send_file(
            BytesIO(pdf_data),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=secure_filename(material["title"]) + ".pdf"
        )

    except Exception as error:

        app.logger.exception("PDF download error: %r", error)
        abort(404)


# ----------------------------------------------------------
# Delete your own material
# ----------------------------------------------------------

@app.route("/materials/delete/<int:material_id>", methods=["POST"])
@login_required
def delete_material(material_id):

    try:

        supabase = get_user_supabase()
        user_id = session.get("user_id")

        response = (
            supabase.table("community_materials")
            .select("*")
            .eq("id", material_id)
            .eq("uploaded_by", user_id)
            .limit(1)
            .execute()
        )

        rows = response.data or []

        if not rows:
            flash("Material not found or you cannot delete it.", "danger")
            return redirect(url_for("all_materials"))

        material = rows[0]

        if material["material_type"] == "pdf" and material.get("file_path"):
            supabase.storage.from_(BUCKET_NAME).remove(
                [material["file_path"]]
            )

        (
            supabase.table("community_materials")
            .delete()
            .eq("id", material_id)
            .eq("uploaded_by", user_id)
            .execute()
        )

        flash("Material deleted successfully.", "success")

    except Exception as error:

        app.logger.exception("Material deletion error: %r", error)
        flash("Unable to delete material.", "danger")

    return redirect(url_for("all_materials"))


@app.route("/subject/<subject_code>")
@login_required
def subject_materials(subject_code):

    subject_map = {
        "MC4102": "Computer Networks",
        "MC4104": "Design And Analysis Of Algorithms",
        "MC4106": "Object Oriented Programming in Java",
        "MC4108": "Software Engineering",
        "MC4112": "Artificial Intelligence"
    }

    subject = subject_map.get(subject_code)

    if not subject:
        return "Subject not found", 404

    supabase = get_user_supabase()

    response = (
        supabase.table("community_materials")
        .select("*")
        .eq("subject", subject)
        .order("created_at", desc=True)
        .execute()
    )

    return render_template(
        "subject_materials.html",
        materials=response.data or [],
        subject=subject,
        subject_code=subject_code
    )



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
