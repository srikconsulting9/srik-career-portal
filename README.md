# SRIK Consulting Services Career Portal

A Python Flask careers site with public job listings, candidate applications, resume uploads, email alerts, and an admin dashboard.

## Features
- Public careers page and job details
- Candidate application form with PDF/DOC/DOCX resume upload (10 MB max)
- Email notification to the configured recruitment mailbox, with resume attached
- Admin login and dashboard
- Create, edit, activate, hold, close, and delete job postings
- View applications, download resumes, and update candidate status
- SQLite database for a simple initial deployment

## Run locally
1. Install Python 3.10+.
2. Create and activate a virtual environment.
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and configure credentials and SMTP.
5. Start: `python app.py`
6. Open `http://127.0.0.1:5000`

## Admin
Default demo login is `admin` / `ChangeMe-Immediately-123!` only when no custom environment values are set. Change it in `.env` before deployment. The initial admin is created on first database initialization.

## Email setup
Configure SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM and CAREERS_EMAIL in `.env`. Use an app password if your provider requires one. The notification is sent to CAREERS_EMAIL and includes the uploaded resume. If SMTP is not configured, applications are still stored and visible in the admin dashboard, but email alerts will not be sent.

## Deployment and domain
Deploy this Flask project to a Python hosting provider that supports persistent storage, environment variables, HTTPS, and a persistent disk for SQLite and uploaded resumes. Set the domain `srikconsulting.chatgpt.site` in the hosting provider's custom-domain settings and follow the DNS instructions provided by that host. This project does not itself provision hosting or control DNS for that domain.

For production, use PostgreSQL or another managed database, private object storage for resumes, regular backups, HTTPS, secure SMTP credentials, and a strong SECRET_KEY. Restrict access to the admin account and review privacy/retention requirements for candidate data. Run behind Gunicorn or another production WSGI server; add `gunicorn` to requirements if your host uses the included Procfile.


## Render deployment (simple persistent-disk setup)
1. Push this project to a private GitHub repository.
2. In Render, create a new **Web Service** and connect that repository.
3. Use build command `pip install -r requirements.txt`.
4. Use start command `gunicorn --bind 0.0.0.0:$PORT app:app`.
5. Choose a paid service plan that supports a persistent disk. Add a disk mounted at `/var/data`.
6. Add these environment variables in Render:
   - `SECRET_KEY`: a long random secret
   - `ADMIN_USERNAME`: your chosen admin username
   - `ADMIN_PASSWORD`: a strong unique password
   - `CAREERS_EMAIL`: the recruitment inbox
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`
   - `DATABASE_PATH`: `/var/data/career_portal.db`
   - `UPLOAD_DIR`: `/var/data/uploads`
7. Deploy. Test job publishing, candidate submission, resume download, and email delivery.
8. Add your custom domain in Render Settings > Custom Domains, then configure the DNS records at the domain provider as Render instructs.

This version uses SQLite on the persistent disk, suitable for a small single-instance initial portal. For higher traffic or multiple app instances, migrate to managed PostgreSQL and dedicated object storage before scaling. Do not use an ephemeral/free filesystem for candidate uploads or the SQLite database.
