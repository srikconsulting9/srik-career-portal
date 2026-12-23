import os, sqlite3, smtplib, secrets
from datetime import datetime
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory, abort
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DATABASE_PATH", str(ROOT / "career_portal.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(ROOT / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
csrf = CSRFProtect(app)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, department TEXT,
            location TEXT, employment_type TEXT, experience TEXT, description TEXT NOT NULL,
            requirements TEXT, status TEXT NOT NULL DEFAULT 'Active',
            created_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER NOT NULL,
            full_name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL,
            location TEXT, experience TEXT, linkedin TEXT, resume TEXT NOT NULL,
            cover_note TEXT, status TEXT NOT NULL DEFAULT 'New', created_at TEXT NOT NULL,
            FOREIGN KEY(job_id) REFERENCES jobs(id))""")
        con.execute("""CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL)""")
        username = os.getenv("ADMIN_USERNAME", "admin")
        password = os.getenv("ADMIN_PASSWORD", "ChangeMe-Immediately-123!")
        existing = con.execute("SELECT id FROM admins WHERE username=?", (username,)).fetchone()
        if not existing:
            con.execute("INSERT INTO admins(username,password_hash) VALUES(?,?)",
                        (username, generate_password_hash(password)))

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def send_notice(subject, body, attachment_path=None):
    host = os.getenv("SMTP_HOST")
    recipient = os.getenv("CAREERS_EMAIL", "careers@srikconsulting.com")
    sender = os.getenv("SMTP_FROM", recipient)
    if not host:
        app.logger.warning("SMTP is not configured. Email notification skipped.")
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, recipient
    msg.set_content(body)
    if attachment_path:
        path = Path(attachment_path)
        data = path.read_bytes()
        ext = path.suffix.lower()
        maintype = "application"
        subtype = "pdf" if ext == ".pdf" else "msword" if ext == ".doc" else "vnd.openxmlformats-officedocument.wordprocessingml.document"
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=path.name)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=20) as server:
        if os.getenv("SMTP_USE_TLS", "true").lower() == "true":
            server.starttls()
        user, pwd = os.getenv("SMTP_USERNAME"), os.getenv("SMTP_PASSWORD")
        if user and pwd:
            server.login(user, pwd)
        server.send_message(msg)
    return True

@app.context_processor
def inject_year():
    return {"year": datetime.now().year}

@app.route("/")
def index():
    with db() as con:
        jobs = con.execute("SELECT * FROM jobs WHERE status='Active' ORDER BY id DESC").fetchall()
    return render_template("index.html", jobs=jobs)

@app.route("/jobs/<int:job_id>")
def job_detail(job_id):
    with db() as con:
        job = con.execute("SELECT * FROM jobs WHERE id=? AND status='Active'", (job_id,)).fetchone()
    if not job: abort(404)
    return render_template("job.html", job=job)

@app.route("/jobs/<int:job_id>/apply", methods=["GET", "POST"])
def apply(job_id):
    with db() as con:
        job = con.execute("SELECT * FROM jobs WHERE id=? AND status='Active'", (job_id,)).fetchone()
    if not job: abort(404)
    if request.method == "POST":
        name = request.form.get("full_name","").strip()
        email = request.form.get("email","").strip()
        phone = request.form.get("phone","").strip()
        resume = request.files.get("resume")
        if not all([name, email, phone, resume]) or not resume.filename:
            flash("Please complete all required fields and attach your resume.", "error")
            return render_template("apply.html", job=job)
        if not allowed_file(resume.filename):
            flash("Please upload a PDF, DOC or DOCX resume.", "error")
            return render_template("apply.html", job=job)
        safe = secure_filename(resume.filename)
        stored = f"{secrets.token_hex(12)}_{safe}"
        path = UPLOAD_DIR / stored
        resume.save(path)
        with db() as con:
            con.execute("""INSERT INTO applications
                (job_id,full_name,email,phone,location,experience,linkedin,resume,cover_note,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (job_id,name,email,phone,request.form.get("location",""),
                 request.form.get("experience",""),request.form.get("linkedin",""),
                 stored,request.form.get("cover_note",""),datetime.utcnow().isoformat(timespec="seconds")))
        body = (f"New application received for: {job['title']}\\n\\n"
                f"Name: {name}\\nEmail: {email}\\nPhone: {phone}\\n"
                f"Location: {request.form.get('location','')}\\nExperience: {request.form.get('experience','')}\\n"
                f"LinkedIn: {request.form.get('linkedin','')}\\n\\n"
                f"Cover note:\\n{request.form.get('cover_note','')}\\n\\n"
                f"Resume file: {stored}")
        try:
            send_notice(f"New Career Application – {job['title']}", body, path)
        except Exception:
            app.logger.exception("Application email could not be sent")
            flash("Your application was saved, but the email notification could not be sent. The recruitment team can still see it in the admin dashboard.", "warning")
            return redirect(url_for("thanks"))
        return redirect(url_for("thanks"))
    return render_template("apply.html", job=job)

@app.route("/thanks")
def thanks():
    return render_template("thanks.html")

@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username, password = request.form.get("username",""), request.form.get("password","")
        with db() as con:
            user = con.execute("SELECT * FROM admins WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["admin_id"] = user["id"]
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")

@app.route("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/admin")
@admin_required
def dashboard():
    with db() as con:
        jobs = con.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
        apps = con.execute("""SELECT a.*,j.title AS job_title FROM applications a
                              JOIN jobs j ON j.id=a.job_id ORDER BY a.id DESC""").fetchall()
        counts = {
            "jobs": con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
            "active": con.execute("SELECT COUNT(*) FROM jobs WHERE status='Active'").fetchone()[0],
            "applications": con.execute("SELECT COUNT(*) FROM applications").fetchone()[0],
            "new": con.execute("SELECT COUNT(*) FROM applications WHERE status='New'").fetchone()[0]}
    return render_template("dashboard.html", jobs=jobs, applications=apps, counts=counts)

@app.route("/admin/jobs/new", methods=["GET","POST"])
@app.route("/admin/jobs/<int:job_id>/edit", methods=["GET","POST"])
@admin_required
def edit_job(job_id=None):
    with db() as con:
        job = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone() if job_id else None
    if job_id and not job: abort(404)
    if request.method == "POST":
        fields = [request.form.get(k,"").strip() for k in
                  ["title","department","location","employment_type","experience","description","requirements","status"]]
        if not fields[0] or not fields[5]:
            flash("Job title and description are required.", "error")
            return render_template("job_form.html", job=job)
        with db() as con:
            if job:
                con.execute("""UPDATE jobs SET title=?,department=?,location=?,employment_type=?,experience=?,
                    description=?,requirements=?,status=? WHERE id=?""", (*fields,job_id))
            else:
                con.execute("""INSERT INTO jobs(title,department,location,employment_type,experience,
                    description,requirements,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (*fields,datetime.utcnow().isoformat(timespec="seconds")))
        flash("Job posting saved.", "success")
        return redirect(url_for("dashboard"))
    return render_template("job_form.html", job=job)

@app.route("/admin/jobs/<int:job_id>/delete", methods=["POST"])
@admin_required
def delete_job(job_id):
    with db() as con:
        con.execute("DELETE FROM jobs WHERE id=?", (job_id,))
    flash("Job posting deleted.", "success")
    return redirect(url_for("dashboard"))

@app.route("/admin/applications/<int:app_id>/status", methods=["POST"])
@admin_required
def update_application(app_id):
    status = request.form.get("status","New")
    if status not in {"New","Reviewing","Shortlisted","Rejected","Hired"}: abort(400)
    with db() as con:
        con.execute("UPDATE applications SET status=? WHERE id=?", (status,app_id))
    flash("Application status updated.", "success")
    return redirect(url_for("dashboard") + "#applications")

@app.route("/admin/resumes/<path:filename>")
@admin_required
def resume_file(filename):
    return send_from_directory(UPLOAD_DIR, filename, as_attachment=True)

@app.errorhandler(413)
def too_large(_):
    flash("File is too large. Maximum upload size is 10 MB.", "error")
    return redirect(request.referrer or url_for("index"))

init_db()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
