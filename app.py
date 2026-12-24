
import os
import uuid
import json
import secrets
import shutil

from pathlib import Path
from functools import wraps
from urllib.parse import quote_plus
from io import BytesIO
from dotenv import load_dotenv

load_dotenv()

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, send_from_directory, abort, send_file
)

from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
from flask_sqlalchemy import SQLAlchemy
from PIL import Image
import qrcode


# =====================================================
# PROJECT DIRECTORIES
# =====================================================

ROOT = Path(__file__).resolve().parent

UPLOAD_ROOT = ROOT / "storage"
EVENT_DIR = UPLOAD_ROOT / "events"
QUERY_DIR = UPLOAD_ROOT / "queries"

for folder in (EVENT_DIR, QUERY_DIR):
    folder.mkdir(parents=True, exist_ok=True)


# =====================================================
# FLASK CONFIGURATION
# =====================================================

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv(
    "SECRET_KEY",
    "change-this-secret-before-deployment"
)

app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024


# =====================================================
# MYSQL DATABASE CONFIGURATION
# =====================================================

DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "1234")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "framefind")

database_url = (
    f"mysql+pymysql://{quote_plus(DB_USER)}:"
    f"{quote_plus(DB_PASSWORD)}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True
}

db = SQLAlchemy(app)


# =====================================================
# ADMIN CONFIGURATION
# =====================================================

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "1234")

# =====================================================
# PHOTO MATCHING CONFIGURATION
# =====================================================

ALLOWED = {"jpg", "jpeg", "png", "webp"}

MATCH_THRESHOLD = float(
    os.getenv("MATCH_THRESHOLD", "0.35")
)


# =====================================================
# MOBILE QR CODE CONFIGURATION
# =====================================================

# Your laptop Wi-Fi IPv4 address
# Change this if your laptop receives a different IP.

PUBLIC_BASE_URL = os.getenv(
    "PUBLIC_BASE_URL",
    "http://10.181.89.31:5000"
)


# =====================================================
# DATABASE MODELS
# =====================================================

class Event(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(160),
        nullable=False
    )

    slug = db.Column(
        db.String(40),
        unique=True,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.now()
    )

    photos = db.relationship(
        "EventPhoto",
        backref="event",
        cascade="all, delete-orphan"
    )


class EventPhoto(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    event_id = db.Column(
        db.Integer,
        db.ForeignKey("event.id"),
        nullable=False
    )

    filename = db.Column(
        db.String(255),
        nullable=False
    )

    embeddings = db.Column(
        db.Text,
        nullable=False,
        default="[]"
    )


# =====================================================
# ADMIN LOGIN DECORATOR
# =====================================================

def admin_required(fn):

    @wraps(fn)
    def wrapper(*args, **kwargs):

        if request.cookies.get("admin_ok") != "1":
            return redirect(url_for("admin_login"))

        return fn(*args, **kwargs)

    return wrapper


# =====================================================
# FILE VALIDATION
# =====================================================

def allowed_file(name):

    return (
        "." in name
        and name.rsplit(".", 1)[1].lower() in ALLOWED
    )


# =====================================================
# FACE EMBEDDING GENERATION
# =====================================================

def face_embeddings(path):

    """
    Generate face embeddings using DeepFace Facenet512.
    """

    from deepface import DeepFace

    results = DeepFace.represent(
        img_path=str(path),
        model_name="Facenet512",
        detector_backend="opencv",
        enforce_detection=True
    )

    return [
        item["embedding"]
        for item in results
    ]


# =====================================================
# IMAGE SAVING
# =====================================================

def save_image(file, destination):

    if not file or not file.filename or not allowed_file(file.filename):

        raise ValueError(
            "Choose a JPG, JPEG, PNG or WEBP image."
        )

    image = Image.open(file.stream).convert("RGB")

    if image.width < 80 or image.height < 80:

        raise ValueError(
            "Image is too small. Please upload a clearer photo."
        )

    image.thumbnail((3000, 3000))

    image.save(
        destination,
        "JPEG",
        quality=90,
        optimize=True
    )

    return destination


# =====================================================
# COSINE DISTANCE
# =====================================================

def cosine_distance(a, b):

    import numpy as np

    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)

    denom = float(
        np.linalg.norm(a) * np.linalg.norm(b)
    )

    if denom == 0:
        return 1.0

    return 1.0 - float(
        np.dot(a, b) / denom
    )


# =====================================================
# HOME PAGE
# =====================================================

@app.route("/")
def index():

    events = Event.query.order_by(
        Event.created_at.desc()
    ).all()

    return render_template(
        "index.html",
        events=events
    )


# =====================================================
# ADMIN LOGIN
# =====================================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        password = request.form.get(
            "password", ""
        )

        if secrets.compare_digest(
            password,
            ADMIN_PASSWORD
        ):

            response = redirect(
                url_for("admin")
            )

            response.set_cookie(
                "admin_ok",
                "1",
                httponly=True,
                samesite="Lax"
            )

            return response

        flash(
            "Incorrect admin password.",
            "error"
        )

    return render_template("login.html")


# =====================================================
# ADMIN LOGOUT
# =====================================================

@app.route("/admin/logout")
def admin_logout():

    response = redirect(
        url_for("index")
    )

    response.delete_cookie("admin_ok")

    return response


# =====================================================
# ADMIN DASHBOARD
# =====================================================

@app.route("/admin")
@admin_required
def admin():

    events = Event.query.order_by(
        Event.created_at.desc()
    ).all()

    return render_template(
        "admin.html",
        events=events
    )


# =====================================================
# CREATE EVENT
# =====================================================

@app.route("/admin/events/create", methods=["POST"])
@admin_required
def create_event():

    name = request.form.get(
        "name", ""
    ).strip()

    if not name:

        flash(
            "Enter an event name.",
            "error"
        )

        return redirect(
            url_for("admin")
        )

    slug = uuid.uuid4().hex[:12]

    event = Event(
        name=name[:160],
        slug=slug
    )

    db.session.add(event)
    db.session.commit()

    (EVENT_DIR / slug).mkdir(
        parents=True,
        exist_ok=True
    )

    flash(
        "Event created. Add the original event photographs below.",
        "success"
    )

    return redirect(
        url_for("event_admin", slug=slug)
    )


# =====================================================
# EVENT ADMIN PAGE
# =====================================================

@app.route("/admin/events/<slug>")
@admin_required
def event_admin(slug):

    event = Event.query.filter_by(
        slug=slug
    ).first_or_404()

    return render_template(
        "event_admin.html",
        event=event
    )


# =====================================================
# UPLOAD EVENT PHOTOS
# =====================================================

@app.route("/admin/events/<slug>/photos", methods=["POST"])
@admin_required
def add_event_photos(slug):

    event = Event.query.filter_by(
        slug=slug
    ).first_or_404()

    files_in = request.files.getlist(
        "photos"
    )

    if not files_in or not any(
        f.filename for f in files_in
    ):

        flash(
            "Select one or more photographs.",
            "error"
        )

        return redirect(
            url_for("event_admin", slug=slug)
        )

    added = 0
    skipped = 0

    for upload in files_in:

        if not upload.filename:
            continue

        filename = uuid.uuid4().hex + ".jpg"

        path = EVENT_DIR / slug / filename

        try:

            save_image(upload, path)

            embeddings = face_embeddings(path)

            if not embeddings:

                path.unlink(missing_ok=True)
                skipped += 1
                continue

            db.session.add(
                EventPhoto(
                    event_id=event.id,
                    filename=filename,
                    embeddings=json.dumps(embeddings)
                )
            )

            added += 1

        except Exception as exc:

            path.unlink(missing_ok=True)
            skipped += 1

            app.logger.warning(
                "Photo skipped: %s",
                exc
            )

    db.session.commit()

    flash(
        f"Added {added} photo(s). Skipped {skipped}; check image quality and face visibility.",
        "success" if added else "error"
    )

    return redirect(
        url_for("event_admin", slug=slug)
    )


# =====================================================
# PUBLIC EVENT PAGE
# =====================================================

@app.route("/event/<slug>")
def event_page(slug):

    event = Event.query.filter_by(
        slug=slug
    ).first_or_404()

    return render_template(
        "upload.html",
        event=event
    )


# =====================================================
# FIND MATCHING PHOTOS
# =====================================================

@app.route("/event/<slug>/find", methods=["POST"])
def find_photos(slug):

    event = Event.query.filter_by(
        slug=slug
    ).first_or_404()

    consent = request.form.get(
        "consent"
    )

    if consent != "yes":

        flash(
            "Please confirm that you have permission to process this face image.",
            "error"
        )

        return redirect(
            url_for("event_page", slug=slug)
        )

    upload = request.files.get(
        "selfie"
    )

    query_name = uuid.uuid4().hex + ".jpg"

    query_path = QUERY_DIR / query_name

    try:

        save_image(
            upload,
            query_path
        )

        query_faces = face_embeddings(
            query_path
        )

        if not query_faces:

            raise ValueError(
                "No face detected. Try a clear, front-facing photo."
            )

        matches = []

        for photo in event.photos:

            try:

                stored = json.loads(
                    photo.embeddings
                )

                if not stored:
                    continue

                best = min(
                    cosine_distance(q, p)
                    for q in query_faces
                    for p in stored
                )

                if best <= MATCH_THRESHOLD:

                    matches.append(
                        (best, photo.filename)
                    )

            except Exception:

                continue

        matches.sort(
            key=lambda item: item[0]
        )

        results = [
            filename
            for _, filename in matches
        ]

        return render_template(
            "results.html",
            event=event,
            results=results
        )

    except ValueError as exc:

        flash(
            str(exc),
            "error"
        )

    except Exception:

        app.logger.exception(
            "Face search failed"
        )

        flash(
            "Face matching could not run. Confirm DeepFace is installed and try another image.",
            "error"
        )

    finally:

        query_path.unlink(
            missing_ok=True
        )

    return redirect(
        url_for("event_page", slug=slug)
    )


# =====================================================
# SERVE EVENT PHOTOS
# =====================================================

@app.route("/photos/<slug>/<filename>")
def event_image(slug, filename):

    event = Event.query.filter_by(
        slug=slug
    ).first_or_404()

    photo = EventPhoto.query.filter_by(
        event_id=event.id,
        filename=filename
    ).first()

    if not photo:
        abort(404)

    return send_from_directory(
        EVENT_DIR / slug,
        filename
    )


# =====================================================
# GENERATE MOBILE-FRIENDLY QR CODE
# =====================================================

@app.route("/qr/<slug>.png")
@admin_required
def qr_code(slug):

    event = Event.query.filter_by(
        slug=slug
    ).first_or_404()

    # Use the laptop Wi-Fi IP instead of localhost
    base_url = os.getenv(
        "PUBLIC_BASE_URL",
        PUBLIC_BASE_URL
    )

    # Build public event URL
    public_url = (
        base_url.rstrip("/")
        + url_for(
            "event_page",
            slug=event.slug
        )
    )

    app.logger.info(
        "Generated QR URL: %s",
        public_url
    )

    # Generate QR image
    image = qrcode.make(
        public_url
    )

    output = BytesIO()

    image.save(
        output,
        format="PNG"
    )

    output.seek(0)

    return send_file(
        output,
        mimetype="image/png",
        download_name=f"{event.slug}-qr.png"
    )


# =====================================================
# HEALTH CHECK
# =====================================================

@app.route("/health")
def health():

    return {
        "status": "ok"
    }


# =====================================================
# CREATE DATABASE TABLES
# =====================================================

with app.app_context():

    db.create_all()



# =====================================================
# DELETE EVENT
# =====================================================

@app.route("/admin/event/<slug>/delete", methods=["POST"])
@admin_required
def delete_event(slug):

    event = Event.query.filter_by(slug=slug).first_or_404()
    event_folder = EVENT_DIR / event.slug

    try:
        # Delete event and associated EventPhoto records
        db.session.delete(event)
        db.session.commit()

    except Exception as e:
        db.session.rollback()
        app.logger.exception("Unable to delete event %s", slug)

        flash(f"Unable to delete event: {str(e)}", "error")
        return redirect(url_for("event_admin", slug=slug))

    # Delete uploaded photographs from storage
    try:
        if event_folder.exists():
            shutil.rmtree(event_folder)

    except OSError:
        app.logger.exception("Unable to remove event folder: %s", event_folder)

        flash(
            "Event deleted from database, but some image files could not be removed.",
            "error"
        )
        return redirect(url_for("admin"))

    flash(
        "Event and all associated photographs deleted successfully.",
        "success"
    )

    return redirect(url_for("admin"))


# =====================================================
# RUN FLASK SERVER
# =====================================================

if __name__ == "__main__":

    print("====================================")
    print("       FRAMEFIND APPLICATION")
    print("====================================")
    print("Local URL: http://127.0.0.1:5000")
    print("Mobile URL:", PUBLIC_BASE_URL)
    print("====================================")

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
