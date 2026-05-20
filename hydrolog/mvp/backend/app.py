"""
HydroLog backend — Flask API.

Endpoints
---------
GET  /health        service liveness check
POST /upload        accept one citizen reading (sensor values + metadata +
                    optional photo), classify it, store it, return JSON
GET  /submissions   list all stored readings (feeds the public map)
GET  /uploads/<f>   serve an uploaded photo

The backend is intentionally small: SQLite for storage, no ORM, no ML.
Every line is meant to be explainable by the team during the defence.
"""

import os
import sqlite3
import datetime

from flask import Flask, request, jsonify, g, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

from classify import classify_reading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
CORS(app)  # allow the static frontend (different port) to call the API
app.config["DB_PATH"] = os.environ.get(
    "HYDROLOG_DB", os.path.join(BASE_DIR, "hydrolog.db"))
app.config["UPLOAD_DIR"] = os.environ.get(
    "HYDROLOG_UPLOADS", os.path.join(BASE_DIR, "uploads"))

ALLOWED_PHOTO = {".jpg", ".jpeg", ".png", ".webp", ".svg"}


# --- database ---------------------------------------------------------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the uploads folder and the submissions table if missing."""
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    db = sqlite3.connect(app.config["DB_PATH"])
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS submissions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at    TEXT NOT NULL,
            lat           REAL,
            lon           REAL,
            depth_m       REAL,
            ph            REAL NOT NULL,
            tds           REAL NOT NULL,
            turbidity     REAL NOT NULL,
            source_type   TEXT,
            comment       TEXT,
            photo         TEXT,
            quality_index INTEGER NOT NULL,
            risk_level    TEXT NOT NULL
        )
        """
    )
    db.commit()
    db.close()


# --- helpers ----------------------------------------------------------------

def _get_field(name, default=None):
    """Read a field from either a form-data POST or a JSON POST."""
    if request.is_json:
        return (request.json or {}).get(name, default)
    return request.form.get(name, default)


def _to_float(value, name, required=True):
    if value is None or value == "":
        if required:
            raise ValueError(f"field '{name}' is required")
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"field '{name}' must be a number")


# --- routes -----------------------------------------------------------------

@app.get("/health")
def health():
    return jsonify(status="ok", service="hydrolog-backend")


@app.post("/upload")
def upload():
    """Accept one HydroLog reading, classify and persist it."""
    try:
        ph = _to_float(_get_field("ph"), "ph")
        tds = _to_float(_get_field("tds"), "tds")
        turbidity = _to_float(_get_field("turbidity"), "turbidity")
        lat = _to_float(_get_field("lat"), "lat", required=False)
        lon = _to_float(_get_field("lon"), "lon", required=False)
        depth = _to_float(_get_field("depth"), "depth", required=False)
    except ValueError as err:
        return jsonify(error=str(err)), 400

    comment = _get_field("comment", "") or ""
    source_type = _get_field("source_type", "unknown") or "unknown"

    # optional photo (multipart requests only)
    photo_name = None
    photo = request.files.get("photo") if request.files else None
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower()
        if ext not in ALLOWED_PHOTO:
            return jsonify(error=f"unsupported photo type '{ext}'"), 400
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S%f")
        photo_name = secure_filename(f"sample_{stamp}{ext}")
        photo.save(os.path.join(app.config["UPLOAD_DIR"], photo_name))

    try:
        result = classify_reading(ph, tds, turbidity)
    except ValueError as err:
        return jsonify(error=str(err)), 400

    created_at = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    db = get_db()
    cur = db.execute(
        """INSERT INTO submissions
           (created_at, lat, lon, depth_m, ph, tds, turbidity,
            source_type, comment, photo, quality_index, risk_level)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (created_at, lat, lon, depth, ph, tds, turbidity,
         source_type, comment, photo_name,
         result["quality_index"], result["risk_level"]),
    )
    db.commit()

    result["id"] = cur.lastrowid
    result["created_at"] = created_at
    result["location"] = {"lat": lat, "lon": lon, "depth_m": depth}
    result["photo_url"] = f"/uploads/{photo_name}" if photo_name else None
    return jsonify(result), 201


@app.get("/submissions")
def submissions():
    """Return every stored reading — consumed by the public map dashboard."""
    rows = get_db().execute(
        "SELECT * FROM submissions ORDER BY id DESC"
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.get("/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory(app.config["UPLOAD_DIR"], filename)


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
