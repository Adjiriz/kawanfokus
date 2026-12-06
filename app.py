from collections import defaultdict, deque
import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import io
import json
import os
import random
import re
import secrets
import smtplib
import socket
import string
import threading
import time
import urllib.error
import urllib.request
from flask import Flask, jsonify, render_template, request, session
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash
import sqlite3
from database import generate_friend_code, get_db_connection, init_db

try:
    from PIL import Image, ImageOps
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        HEIF_SUPPORTED = True
    except ImportError:
        HEIF_SUPPORTED = False
except ImportError:
    Image = None
    ImageOps = None
    HEIF_SUPPORTED = False


def _load_local_env():
    """Memuat variabel dari file .env lokal (jika ada) tanpa library tambahan."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_local_env()

ALLOWED_EMAIL_DOMAIN = "@ui.ac.id"
OTP_EXPIRY_MINUTES = 10
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9._]{4,20}$")
AI_OLLAMA_COOLDOWN_SECONDS = 15 * 60  # Maks 1x panggil Ollama tiap 15 menit per user


def _validate_username(username):
    """Validasi username standar: 4-20 karakter, huruf/angka/titik/underscore, tanpa spasi."""
    if not username or len(username) < 4 or len(username) > 20:
        return "Username harus terdiri dari 4–20 karakter."
    if " " in username:
        return "Username tidak boleh mengandung spasi."
    if not USERNAME_REGEX.match(username) or username.startswith(".") or username.endswith(".") or ".." in username:
        return "Username hanya boleh huruf, angka, titik (.), atau underscore (_)."
    return None


def _is_allowed_ui_email(email):
    """Memastikan email memiliki format valid dan berakhiran @ui.ac.id."""
    if not email or "@" not in email or " " in email:
        return False
    local_part, _, domain = email.partition("@")
    return bool(local_part) and domain.lower() == "ui.ac.id"


def _generate_otp_code():
    """Membuat kode OTP 6 digit acak secara kriptografis."""
    return f"{secrets.randbelow(900000) + 100000}"


def _send_otp_email(to_email, username, otp_code):
    """Mengirim email OTP 6 digit via SendGrid HTTPS API (prioritas/PythonAnywhere) atau fallback SMTP (lokal)."""
    subject = f"[{otp_code}] Kode Verifikasi KawanFokus"
    plain_body = (
        f"Halo {username},\n\n"
        f"Kode OTP verifikasi akun KawanFokus kamu adalah: {otp_code}\n"
        f"Kode ini berlaku selama {OTP_EXPIRY_MINUTES} menit.\n\n"
        "Jika kamu tidak merasa mendaftar, abaikan email ini."
    )
    html_body = f"""
        <div style="font-family:Poppins,Arial,sans-serif;max-width:420px;margin:0 auto;padding:24px;border:1px solid #eee;border-radius:16px;color:#1F3859;">
          <h2 style="margin:0 0 8px;">Verifikasi Akun KawanFokus</h2>
          <p style="font-size:14px;color:#475569;">Halo <strong>{username}</strong>, gunakan kode OTP berikut untuk mengaktifkan akun UI kamu:</p>
          <div style="margin:20px 0;padding:16px;background:#FFF3D6;border-radius:12px;text-align:center;font-size:32px;font-weight:700;letter-spacing:8px;color:#1F3859;">
            {otp_code}
          </div>
          <p style="font-size:12px;color:#64748B;">Kode berlaku selama {OTP_EXPIRY_MINUTES} menit. Jangan bagikan kode ini kepada siapa pun.</p>
        </div>
    """

    # 1. Prioritas: SendGrid HTTPS API (aman untuk PythonAnywhere Beginner / Free tier)
    sendgrid_api_key = os.environ.get("SENDGRID_API_KEY", "").strip()
    sendgrid_from_email = os.environ.get("SENDGRID_FROM_EMAIL", "").strip()
    if sendgrid_api_key:
        from_email = sendgrid_from_email or os.environ.get("SMTP_EMAIL", "").strip()
        if not from_email:
            return "error", "SENDGRID_FROM_EMAIL belum dikonfigurasi di file .env."

        payload = {
            "personalizations": [
                {
                    "to": [{"email": to_email}]
                }
            ],
            "from": {
                "email": from_email,
                "name": "KawanFokus"
            },
            "subject": subject,
            "content": [
                {"type": "text/plain", "value": plain_body},
                {"type": "text/html", "value": html_body}
            ]
        }
        req = urllib.request.Request(
            "https://api.sendgrid.com/v3/mail/send",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {sendgrid_api_key}",
                "Content-Type": "application/json",
                "User-Agent": "KawanFokus/1.0"
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if 200 <= resp.status < 300:
                    print(f"[OTP][SendGrid] {to_email} -> {otp_code}")
                    return "sendgrid", None
                return "error", f"SendGrid mengembalikan status tak terduga ({resp.status})."
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            print(f"[OTP][SendGrid Error] HTTP {exc.code}: {err_body}")
            if exc.code in (401, 403):
                return "error", "Autentikasi SendGrid gagal. Pastikan SENDGRID_API_KEY valid dan SENDGRID_FROM_EMAIL sudah diverifikasi (Single Sender Verification)."
            return "error", f"Gagal mengirim email OTP via SendGrid (HTTP {exc.code}). Periksa log server untuk detailnya."
        except Exception as exc:
            print(f"[OTP][SendGrid Error] {exc}")
            return "error", "Gagal terhubung ke SendGrid API. Periksa koneksi internet dan konfigurasi .env."

    # 2. Fallback: SMTP (Gmail) untuk environment lokal
    smtp_email = os.environ.get("SMTP_EMAIL", "").strip()
    smtp_password = os.environ.get("SMTP_APP_PASSWORD", "").strip().replace(" ", "")
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))

    if not smtp_email or not smtp_password:
        return "error", "Email pengirim belum dikonfigurasi. Isi SENDGRID_API_KEY & SENDGRID_FROM_EMAIL (PythonAnywhere) atau SMTP_EMAIL & SMTP_APP_PASSWORD (lokal) di file .env lalu restart server."

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"KawanFokus <{smtp_email}>"
    msg["To"] = to_email
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
        print(f"[OTP][SMTP] {to_email} -> {otp_code}")
        return "smtp", None
    except smtplib.SMTPAuthenticationError:
        return "error", "Login SMTP gagal. Pastikan SMTP_EMAIL dan SMTP_APP_PASSWORD (App Password 16 digit) di .env sudah benar."
    except Exception:
        return "error", "Gagal mengirim email OTP. Pastikan laptop terhubung ke internet dan konfigurasi .env benar."

def _load_or_create_secret_key():
    """Memuat SECRET_KEY dari .env atau membuat key lokal permanen (.secret_key) agar cookie session aman."""
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    key_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".secret_key")
    if os.path.isfile(key_path):
        try:
            with open(key_path, "r", encoding="utf-8") as f:
                saved = f.read().strip()
                if saved:
                    return saved
        except OSError:
            pass
    generated = secrets.token_hex(32)
    try:
        with open(key_path, "w", encoding="utf-8") as f:
            f.write(generated)
    except OSError:
        pass
    return generated


app = Flask(__name__)
app.config["SECRET_KEY"] = _load_or_create_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=14)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024  # Batas keras 6 MB per request
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 300
CORS(app, supports_credentials=True)

# Pastikan tabel database tersedia setiap kali aplikasi dijalankan
init_db()

# Kuota anti-spam per akun
MAX_COURSES_PER_USER = 20
MAX_GOALS_PER_USER = 100
MAX_ROOMS_PER_USER = 5

# Thread-safe in-memory rate limiter (melindungi register, OTP, dan login)
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS = defaultdict(deque)

# Thread-safe in-memory active visitor tracker (0 query DB per request)
_ACTIVE_LOCK = threading.Lock()
_ACTIVE_VISITORS = {}

PUBLIC_API_PATHS = {
    "/api/health",
    "/api/register",
    "/api/verify-otp",
    "/api/resend-otp",
    "/api/login",
    "/api/logout",
}


def _get_client_ip():
    """Mengambil IP klien asli (mendukung proxy seperti Tailscale Funnel)."""
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or request.remote_addr or "unknown"


def _check_rate_limit(bucket, key, limit, window_seconds):
    """Mengembalikan (allowed: bool, retry_after_seconds: int)."""
    now = time.monotonic()
    full_key = f"{bucket}:{key}"
    with _RATE_LOCK:
        dq = _RATE_BUCKETS[full_key]
        while dq and (now - dq[0]) > window_seconds:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_seconds - (now - dq[0])))
            return False, retry_after
        dq.append(now)
        return True, 0


def _cleanup_stale_unverified_users(conn):
    """Menghapus akun belum terverifikasi yang OTP-nya sudah kedaluwarsa > 24 jam."""
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    conn.execute(
        "DELETE FROM users WHERE is_verified = 0 AND otp_expires_at IS NOT NULL AND otp_expires_at < ?",
        (cutoff,)
    )


@app.errorhandler(413)
def payload_too_large(_err):
    return jsonify({"error": "Ukuran data/file terlalu besar (maksimal 6 MB)."}), 413


@app.before_request
def enforce_api_session():
    """Memastikan seluruh endpoint /api/* privat memakai signed session cookie dan mencatat pengunjung aktif di RAM."""
    if request.method == "OPTIONS":
        return None

    # Catat aktivitas pengunjung di RAM (abaikan aset statis & endpoint internal)
    if not request.path.startswith(("/static/", "/internal/")):
        uid = session.get("user_id")
        uname = session.get("username") or ("User#" + str(uid) if uid else "Guest")
        ip = _get_client_ip()
        key = f"user:{uid}" if uid else f"guest:{ip}"
        now_ts = time.time()
        with _ACTIVE_LOCK:
            _ACTIVE_VISITORS[key] = {
                "ip": ip,
                "user_id": uid,
                "username": uname,
                "last_path": request.path,
                "last_seen": datetime.now().strftime("%H:%M:%S"),
                "last_seen_ts": now_ts,
            }

    if request.path.startswith("/api/") and request.path not in PUBLIC_API_PATHS:
        if not session.get("user_id"):
            return jsonify({
                "error": "Sesi login diperlukan. Silakan masuk kembali.",
                "auth_required": True
            }), 401
    return None


def get_request_user_id(data=None):
    """Mengambil user_id terverifikasi dari signed session cookie Flask."""
    uid = session.get("user_id")
    return int(uid) if uid else None


# ==========================================
# HALAMAN FRONTEND (HTML TEMPLATES)
# ==========================================

@app.route("/", methods=["GET"])
def index_page():
    """Halaman Splash Screen / Welcome."""
    return render_template("index.html")


@app.route("/login", methods=["GET"])
def login_page():
    """Halaman Login."""
    return render_template("login.html")


@app.route("/signup", methods=["GET"])
def signup_page():
    """Halaman Sign Up / Registrasi."""
    return render_template("signup.html")


@app.route("/home", methods=["GET"])
def home_page():
    """Halaman Utama (Homepage)."""
    return render_template("home.html", active_tab="home")


@app.route("/target", methods=["GET"])
def target_page():
    """Halaman Your Target (daftar mata kuliah & target belajar)."""
    return render_template("target.html", active_tab="target")


@app.route("/timer", methods=["GET"])
def timer_page():
    """Halaman Focus Timer (placeholder tahap 1)."""
    return render_template("timer.html", active_tab="timer")


@app.route("/room", methods=["GET"])
def room_page():
    """Halaman Virtual Study Room."""
    return render_template("room.html", active_tab="room")


@app.route("/challenge", methods=["GET"])
def challenge_page():
    """Halaman Weekly Challenges."""
    return render_template("challenge.html", active_tab="challenge")


@app.route("/progress", methods=["GET"])
def progress_page():
    """Halaman Progress & Streak (placeholder tahap 1)."""
    return render_template("progress.html", active_tab="progress")


@app.route("/social", methods=["GET"])
def social_page():
    """Halaman Social & Active Friends."""
    return render_template("social.html", active_tab="social")


@app.route("/api/health", methods=["GET"])
def health_check():
    """Cek apakah server backend menyala."""
    return jsonify({
        "status": "ok",
        "app": "KawanFokus API",
        "message": "Server backend berjalan lancar!"
    })


# ==========================================
# ENDPOINT AUTENTIKASI (REGISTER & LOGIN)
# ==========================================

@app.route("/api/register", methods=["POST"])
def register():
    """Mendaftarkan pengguna baru khusus @ui.ac.id dan mengirim kode OTP 6 digit."""
    allowed, retry = _check_rate_limit("register", _get_client_ip(), limit=5, window_seconds=900)
    if not allowed:
        return jsonify({"error": f"Terlalu banyak percobaan pendaftaran. Coba lagi dalam {retry} detik."}), 429

    data = request.get_json(silent=True) or {}
    username = (data.get("username") or data.get("fullname") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not username or not email or not password:
        return jsonify({"error": "Username, email, dan kata sandi wajib diisi."}), 400

    username_err = _validate_username(username)
    if username_err:
        return jsonify({"error": username_err}), 400

    if not _is_allowed_ui_email(email):
        return jsonify({"error": "Pendaftaran hanya diperbolehkan menggunakan email @ui.ac.id."}), 400

    if len(password) < 8:
        return jsonify({"error": "Kata sandi minimal 8 karakter."}), 400

    password_hash = generate_password_hash(password)
    otp_code = _generate_otp_code()
    otp_expires_at = (datetime.now(timezone.utc) + timedelta(minutes=OTP_EXPIRY_MINUTES)).isoformat()

    conn = get_db_connection()
    _cleanup_stale_unverified_users(conn)
    cursor = conn.cursor()

    existing = conn.execute(
        "SELECT id, is_verified FROM users WHERE LOWER(email) = ?",
        (email,)
    ).fetchone()

    try:
        if existing and not existing["is_verified"]:
            cursor.execute("""
                UPDATE users
                SET username = ?, password_hash = ?, otp_code = ?, otp_expires_at = ?
                WHERE id = ?
            """, (username, password_hash, otp_code, otp_expires_at, existing["id"]))
            conn.commit()
        else:
            friend_code = generate_friend_code(conn)
            cursor.execute("""
                INSERT INTO users (username, email, password_hash, is_verified, otp_code, otp_expires_at, friend_code)
                VALUES (?, ?, ?, 0, ?, ?, ?)
            """, (username, email, password_hash, otp_code, otp_expires_at, friend_code))
            conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Email atau nama pengguna sudah terdaftar."}), 409
    conn.close()

    delivery, send_err = _send_otp_email(email, username, otp_code)
    if delivery == "error":
        return jsonify({"error": send_err}), 500

    return jsonify({
        "message": f"Kode OTP 6 digit telah dikirim ke {email}.",
        "requires_verification": True,
        "email": email
    }), 201


@app.route("/api/verify-otp", methods=["POST"])
def verify_otp():
    """Memverifikasi kode OTP 6 digit untuk mengaktifkan akun pengguna."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    otp = (data.get("otp") or "").strip()

    allowed, retry = _check_rate_limit("verify_otp", f"{_get_client_ip()}:{email}", limit=8, window_seconds=600)
    if not allowed:
        return jsonify({"error": f"Terlalu banyak percobaan OTP. Coba lagi dalam {retry} detik."}), 429

    if not email or not otp:
        return jsonify({"error": "Email dan kode OTP wajib diisi."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, email, is_verified, otp_code, otp_expires_at, current_streak, avatar_url, friend_code FROM users WHERE LOWER(email) = ?",
        (email,)
    ).fetchone()

    if not user:
        conn.close()
        return jsonify({"error": "Akun tidak ditemukan."}), 404

    if user["is_verified"]:
        conn.close()
        return jsonify({
            "message": "Akun sudah terverifikasi.",
            "user": {
                "user_id": user["id"],
                "username": user["username"],
                "email": user["email"],
                "current_streak": user["current_streak"] or 0,
                "avatar_url": user["avatar_url"] or "",
                "friend_code": user["friend_code"] or ""
            }
        }), 200

    if not user["otp_code"] or user["otp_code"] != otp:
        conn.close()
        return jsonify({"error": "Kode OTP salah. Periksa kembali email kamu."}), 400

    if user["otp_expires_at"]:
        try:
            expires_dt = datetime.fromisoformat(user["otp_expires_at"])
            if datetime.now(timezone.utc) > expires_dt:
                conn.close()
                return jsonify({"error": "Kode OTP sudah kedaluwarsa. Silakan kirim ulang OTP."}), 400
        except ValueError:
            pass

    conn.execute(
        "UPDATE users SET is_verified = 1, otp_code = NULL, otp_expires_at = NULL WHERE id = ?",
        (user["id"],)
    )
    conn.commit()
    conn.close()

    session.permanent = True
    session["user_id"] = user["id"]
    session["username"] = user["username"]

    return jsonify({
        "message": "Verifikasi berhasil! Akunmu sudah aktif.",
        "user": {
            "user_id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "current_streak": user["current_streak"] or 0,
            "avatar_url": user["avatar_url"] or "",
            "friend_code": user["friend_code"] or ""
        }
    }), 200


@app.route("/api/resend-otp", methods=["POST"])
def resend_otp():
    """Mengirim ulang kode OTP 6 digit baru untuk akun yang belum terverifikasi."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()

    allowed, retry = _check_rate_limit("resend_otp", f"{_get_client_ip()}:{email}", limit=5, window_seconds=900)
    if not allowed:
        return jsonify({"error": f"Terlalu sering meminta OTP. Coba lagi dalam {retry} detik."}), 429

    if not email:
        return jsonify({"error": "Email wajib diisi."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, is_verified FROM users WHERE LOWER(email) = ?",
        (email,)
    ).fetchone()

    if not user:
        conn.close()
        return jsonify({"error": "Email tidak ditemukan."}), 404

    if user["is_verified"]:
        conn.close()
        return jsonify({"error": "Akun ini sudah terverifikasi. Silakan langsung login."}), 400

    otp_code = _generate_otp_code()
    otp_expires_at = (datetime.now(timezone.utc) + timedelta(minutes=OTP_EXPIRY_MINUTES)).isoformat()
    conn.execute(
        "UPDATE users SET otp_code = ?, otp_expires_at = ? WHERE id = ?",
        (otp_code, otp_expires_at, user["id"])
    )
    conn.commit()
    conn.close()

    delivery, send_err = _send_otp_email(email, user["username"], otp_code)
    if delivery == "error":
        return jsonify({"error": send_err}), 500

    return jsonify({"message": f"Kode OTP baru telah dikirim ke {email}."}), 200


@app.route("/api/login", methods=["POST"])
def login():
    """Memverifikasi kredensial pengguna dari tabel users."""
    allowed, retry = _check_rate_limit("login", _get_client_ip(), limit=10, window_seconds=600)
    if not allowed:
        return jsonify({"error": f"Terlalu banyak percobaan login. Coba lagi dalam {retry} detik."}), 429

    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email dan kata sandi wajib diisi."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, email, password_hash, current_streak, is_verified, avatar_url, friend_code FROM users WHERE LOWER(email) = ?",
        (email,)
    ).fetchone()
    conn.close()

    if not user:
        return jsonify({"error": "Email atau kata sandi salah."}), 401

    stored_hash = user["password_hash"]
    # Mendukung password ter-hash (werkzeug) maupun akun demo awal ('demo123')
    is_valid = False
    if stored_hash.startswith(("scrypt:", "pbkdf2:")):
        is_valid = check_password_hash(stored_hash, password)
    else:
        is_valid = (stored_hash == password)

    if not is_valid:
        return jsonify({"error": "Email atau kata sandi salah."}), 401

    if not user["is_verified"]:
        return jsonify({
            "error": "Email belum diverifikasi. Silakan masukkan kode OTP terlebih dahulu.",
            "requires_verification": True,
            "email": user["email"]
        }), 403

    session.permanent = True
    session["user_id"] = user["id"]
    session["username"] = user["username"]

    return jsonify({
        "message": "Login berhasil!",
        "user": {
            "user_id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "current_streak": user["current_streak"],
            "avatar_url": user["avatar_url"] or "",
            "friend_code": user["friend_code"] or ""
        }
    }), 200


@app.route("/api/logout", methods=["POST"])
def logout():
    """Menghapus sesi login dari server."""
    session.clear()
    return jsonify({"message": "Logout berhasil."}), 200


# ==========================================
# ENDPOINT PROFIL PENGGUNA (USERNAME, AVATAR, KODE UNIK)
# ==========================================

@app.route("/api/profile", methods=["GET"])
def get_profile():
    """Mengambil profil pengguna yang sedang login."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, email, current_streak, avatar_url, friend_code FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    conn.close()

    if not user:
        return jsonify({"error": "Pengguna tidak ditemukan."}), 404

    return jsonify({
        "user_id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "current_streak": user["current_streak"] or 0,
        "avatar_url": user["avatar_url"] or "",
        "friend_code": user["friend_code"] or ""
    })


@app.route("/api/profile", methods=["PATCH"])
def update_profile():
    """Memperbarui username dan/atau foto profil (hasil kompresi) milik pengguna."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)

    new_username = data.get("username")
    new_avatar = data.get("avatar_url")

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, email, current_streak, avatar_url, friend_code FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    if not user:
        conn.close()
        return jsonify({"error": "Pengguna tidak ditemukan."}), 404

    updated_username = user["username"]
    updated_avatar = user["avatar_url"]

    if new_username is not None:
        cleaned = str(new_username).strip()
        username_err = _validate_username(cleaned)
        if username_err:
            conn.close()
            return jsonify({"error": username_err}), 400
        updated_username = cleaned

    if new_avatar is not None:
        avatar_str = str(new_avatar).strip()
        if avatar_str != "":
            if not avatar_str.startswith("data:image/"):
                conn.close()
                return jsonify({"error": "Format gambar tidak valid."}), 400
            # Batas hasil kompresi ~350 KB (base64)
            if len(avatar_str) > 480_000:
                conn.close()
                return jsonify({"error": "Ukuran gambar setelah kompresi terlalu besar."}), 400
        updated_avatar = avatar_str or None

    try:
        conn.execute(
            "UPDATE users SET username = ?, avatar_url = ? WHERE id = ?",
            (updated_username, updated_avatar, user_id)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Username sudah digunakan pengguna lain."}), 409

    conn.close()
    session["username"] = updated_username
    return jsonify({
        "message": "Profil berhasil diperbarui!",
        "user": {
            "user_id": user["id"],
            "username": updated_username,
            "email": user["email"],
            "current_streak": user["current_streak"] or 0,
            "avatar_url": updated_avatar or "",
            "friend_code": user["friend_code"] or ""
        }
    })


@app.route("/api/profile/avatar", methods=["POST"])
def upload_avatar_file():
    """Mengunggah, mengonversi (termasuk HEIC/HEIF), crop persegi, dan kompres foto profil di server."""
    if Image is None:
        return jsonify({"error": "Library Pillow belum terinstal di server."}), 500

    user_id = get_request_user_id()
    file = request.files.get("avatar")
    if not file or not file.filename:
        return jsonify({"error": "File gambar wajib diunggah."}), 400

    raw_bytes = file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        return jsonify({"error": "Ukuran file maksimal 5 MB."}), 400

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB",):
            img = img.convert("RGB")

        w, h = img.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        img = img.crop((left, top, left + side, top + side))
        img = img.resize((256, 256), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        avatar_data_url = f"data:image/jpeg;base64,{b64}"
    except Exception:
        return jsonify({"error": "Gagal memproses gambar. Pastikan file gambar/HEIC tidak rusak."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, email, current_streak, friend_code FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    if not user:
        conn.close()
        return jsonify({"error": "Pengguna tidak ditemukan."}), 404

    conn.execute("UPDATE users SET avatar_url = ? WHERE id = ?", (avatar_data_url, user_id))
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Foto profil berhasil diperbarui!",
        "user": {
            "user_id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "current_streak": user["current_streak"] or 0,
            "avatar_url": avatar_data_url,
            "friend_code": user["friend_code"] or ""
        }
    })


# ==========================================
# ENDPOINT MATA KULIAH (COURSES)
# ==========================================

@app.route("/api/courses", methods=["GET"])
def get_courses():
    """Mengambil semua daftar mata kuliah milik pengguna."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    courses = conn.execute(
        "SELECT id, name FROM courses WHERE user_id = ? ORDER BY id DESC",
        (user_id,)
    ).fetchall()
    conn.close()

    return jsonify([dict(row) for row in courses])


@app.route("/api/courses", methods=["POST"])
def create_course():
    """Menambahkan mata kuliah baru."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    name = (data.get("name") or "").strip()

    if not name:
        return jsonify({"error": "Nama mata kuliah tidak boleh kosong."}), 400

    conn = get_db_connection()
    course_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM courses WHERE user_id = ?",
        (user_id,)
    ).fetchone()["cnt"]
    if course_cnt >= MAX_COURSES_PER_USER:
        conn.close()
        return jsonify({"error": f"Maksimal {MAX_COURSES_PER_USER} mata kuliah per akun."}), 400

    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO courses (user_id, name) VALUES (?, ?)",
        (user_id, name)
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    return jsonify({"id": new_id, "name": name}), 201


@app.route("/api/courses/<int:course_id>", methods=["DELETE"])
def delete_course(course_id):
    """Menghapus mata kuliah beserta target belajar di dalamnya."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM courses WHERE id = ? AND user_id = ?",
        (course_id, user_id)
    )
    conn.commit()
    deleted = cursor.rowcount
    conn.close()

    if deleted == 0:
        return jsonify({"error": "Mata kuliah tidak ditemukan."}), 404

    return jsonify({"message": "Mata kuliah dihapus.", "id": course_id})


# ==========================================
# ENDPOINT TARGET BELAJAR (PERSONAL GOALS)
# ==========================================

@app.route("/api/goals", methods=["GET"])
def get_goals():
    """Mengambil daftar target belajar beserta ringkasan progres selesai."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT g.id, g.title, g.status, g.course_id, c.name AS course_name
        FROM goals g
        JOIN courses c ON g.course_id = c.id
        WHERE g.user_id = ?
        ORDER BY g.id DESC
    """, (user_id,)).fetchall()
    conn.close()

    goals_list = [dict(row) for row in rows]
    total_goals = len(goals_list)
    completed_goals = sum(1 for g in goals_list if g["status"] == "done")
    progress_percent = round((completed_goals / total_goals) * 100) if total_goals > 0 else 0

    return jsonify({
        "summary": {
            "total": total_goals,
            "completed": completed_goals,
            "progress_percent": progress_percent
        },
        "goals": goals_list
    })


@app.route("/api/goals", methods=["POST"])
def create_goal():
    """Menambahkan butir target belajar baru pada mata kuliah tertentu."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    course_id = data.get("course_id")
    title = (data.get("title") or "").strip()

    if not course_id or not title:
        return jsonify({"error": "Nama mata kuliah dan judul target belajar tidak boleh kosong."}), 400

    conn = get_db_connection()
    course = conn.execute(
        "SELECT id FROM courses WHERE id = ? AND user_id = ?",
        (course_id, user_id)
    ).fetchone()

    if not course:
        conn.close()
        return jsonify({"error": "Mata kuliah tidak ditemukan."}), 404

    goal_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM goals WHERE user_id = ?",
        (user_id,)
    ).fetchone()["cnt"]
    if goal_cnt >= MAX_GOALS_PER_USER:
        conn.close()
        return jsonify({"error": f"Maksimal {MAX_GOALS_PER_USER} target belajar per akun."}), 400

    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO goals (user_id, course_id, title, status) VALUES (?, ?, ?, 'todo')",
        (user_id, course_id, title)
    )
    conn.commit()
    conn.execute("DELETE FROM ai_summaries WHERE user_id = ?", (user_id,))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    return jsonify({
        "id": new_id,
        "course_id": course_id,
        "title": title,
        "status": "todo"
    }), 201


@app.route("/api/goals/<int:goal_id>", methods=["PATCH"])
def update_goal_status(goal_id):
    """Memperbarui status target belajar ('todo', 'in_progress', atau 'done')."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    new_status = data.get("status")

    if new_status not in ("todo", "in_progress", "done"):
        return jsonify({"error": "Status harus berupa 'todo', 'in_progress', atau 'done'."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE goals SET status = ? WHERE id = ? AND user_id = ?",
        (new_status, goal_id, user_id)
    )
    updated = cursor.rowcount
    if updated == 0:
        conn.close()
        return jsonify({"error": "Target belajar tidak ditemukan."}), 404

    conn.execute("DELETE FROM ai_summaries WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

    return jsonify({"id": goal_id, "status": new_status})


@app.route("/api/goals/<int:goal_id>", methods=["DELETE"])
def delete_goal(goal_id):
    """Menghapus target belajar milik pengguna."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM goals WHERE id = ? AND user_id = ?",
        (goal_id, user_id)
    )
    conn.commit()
    deleted = cursor.rowcount
    conn.close()

    if deleted == 0:
        return jsonify({"error": "Target belajar tidak ditemukan."}), 404

    return jsonify({"message": "Target belajar dihapus.", "id": goal_id})


# ==========================================
# ENDPOINT SESI FOCUS TIMER (FOCUS SESSIONS)
# ==========================================

def _update_user_streak(conn, user_id):
    """Memperbarui current_streak dan last_study_date pengguna saat sesi selesai."""
    today_str = datetime.now().strftime("%Y-%m-%d")
    yesterday_str = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    row = conn.execute(
        "SELECT current_streak, last_study_date FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    if not row:
        return 0

    current_streak = row["current_streak"] or 0
    last_date = row["last_study_date"]

    if last_date == today_str:
        return current_streak
    elif last_date == yesterday_str:
        new_streak = current_streak + 1
    else:
        new_streak = 1

    conn.execute(
        "UPDATE users SET current_streak = ?, last_study_date = ? WHERE id = ?",
        (new_streak, today_str, user_id)
    )
    return new_streak


@app.route("/api/sessions", methods=["GET"])
def get_sessions():
    """Mengambil riwayat sesi fokus, sesi aktif (jika ada), dan ringkasan hari ini."""
    user_id = get_request_user_id()
    conn = get_db_connection()

    rows = conn.execute("""
        SELECT fs.id, fs.goal_id, fs.duration_minutes, fs.status, fs.started_at, fs.end_time,
               g.title AS goal_title, c.name AS course_name
        FROM focus_sessions fs
        LEFT JOIN goals g ON fs.goal_id = g.id
        LEFT JOIN courses c ON g.course_id = c.id
        WHERE fs.user_id = ?
        ORDER BY fs.id DESC
        LIMIT 20
    """, (user_id,)).fetchall()

    today_str = datetime.now().strftime("%Y-%m-%d")
    today_row = conn.execute("""
        SELECT COUNT(*) AS completed_count,
               COALESCE(SUM(duration_minutes), 0) AS total_minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed' AND date(started_at, 'localtime') = ?
    """, (user_id, today_str)).fetchone()

    user_row = conn.execute(
        "SELECT current_streak FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    conn.close()

    sessions_list = [dict(row) for row in rows]
    active_session = next((s for s in sessions_list if s["status"] == "running"), None)

    return jsonify({
        "active_session": active_session,
        "today": {
            "completed_sessions": today_row["completed_count"] if today_row else 0,
            "total_minutes": today_row["total_minutes"] if today_row else 0,
            "current_streak": user_row["current_streak"] if user_row else 0
        },
        "sessions": sessions_list
    })


@app.route("/api/sessions", methods=["POST"])
def create_session():
    """Memulai sesi Focus Timer baru."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    goal_id = data.get("goal_id")

    try:
        duration_minutes = int(data.get("duration_minutes", 25))
    except (TypeError, ValueError):
        return jsonify({"error": "Durasi sesi harus berupa angka (menit)."}), 400

    if duration_minutes < 0 or duration_minutes > 360:
        return jsonify({"error": "Durasi sesi harus antara 0 hingga 360 menit."}), 400

    conn = get_db_connection()

    if goal_id is not None and goal_id != "":
        try:
            goal_id = int(goal_id)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({"error": "ID target belajar tidak valid."}), 400

        goal = conn.execute(
            "SELECT id FROM goals WHERE id = ? AND user_id = ?",
            (goal_id, user_id)
        ).fetchone()
        if not goal:
            conn.close()
            return jsonify({"error": "Target belajar tidak ditemukan."}), 404
    else:
        goal_id = None

    # Tutup sesi 'running' sebelumnya agar hanya ada 1 sesi aktif per pengguna
    conn.execute(
        "UPDATE focus_sessions SET status = 'aborted' WHERE user_id = ? AND status = 'running'",
        (user_id,)
    )

    end_dt = datetime.now(timezone.utc) + timedelta(minutes=duration_minutes)
    end_time_iso = end_dt.isoformat()

    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO focus_sessions (user_id, goal_id, duration_minutes, status, end_time)
        VALUES (?, ?, ?, 'running', ?)
    """, (user_id, goal_id, duration_minutes, end_time_iso))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    return jsonify({
        "id": new_id,
        "goal_id": goal_id,
        "duration_minutes": duration_minutes,
        "status": "running",
        "end_time": end_time_iso
    }), 201


@app.route("/api/sessions/<int:session_id>", methods=["PATCH"])
def update_session(session_id):
    """Menyelesaikan ('completed') atau membatalkan ('aborted') sesi fokus."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    new_status = data.get("status")

    if new_status not in ("completed", "aborted"):
        return jsonify({"error": "Status sesi harus 'completed' atau 'aborted'."}), 400

    duration_override = data.get("duration_minutes")
    if duration_override is not None:
        try:
            duration_override = int(duration_override)
            if duration_override < 0 or duration_override > 360:
                raise ValueError
        except (TypeError, ValueError):
            return jsonify({"error": "Durasi sesi tidak valid."}), 400

    conn = get_db_connection()
    existing = conn.execute(
        "SELECT id, duration_minutes FROM focus_sessions WHERE id = ? AND user_id = ?",
        (session_id, user_id)
    ).fetchone()

    if not existing:
        conn.close()
        return jsonify({"error": "Sesi fokus tidak ditemukan."}), 404

    final_duration = duration_override if duration_override is not None else existing["duration_minutes"]
    now_iso = datetime.now(timezone.utc).isoformat()

    conn.execute("""
        UPDATE focus_sessions
        SET status = ?, duration_minutes = ?, end_time = ?
        WHERE id = ? AND user_id = ?
    """, (new_status, final_duration, now_iso, session_id, user_id))

    current_streak = None
    if new_status == "completed":
        current_streak = _update_user_streak(conn, user_id)
        conn.execute("DELETE FROM ai_summaries WHERE user_id = ?", (user_id,))

    conn.commit()
    conn.close()

    return jsonify({
        "id": session_id,
        "status": new_status,
        "duration_minutes": final_duration,
        "current_streak": current_streak
    })


@app.route("/api/timer/settings", methods=["GET"])
def get_timer_settings():
    """Mengambil preferensi mode & durasi timer yang tersimpan pada akun pengguna."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    row = conn.execute("""
        SELECT preferred_mode, pomo_focus, pomo_short, pomo_long, pomo_cycles, custom_minutes
        FROM user_timer_settings
        WHERE user_id = ?
    """, (user_id,)).fetchone()
    conn.close()

    if not row:
        return jsonify({
            "preferred_mode": "pomodoro",
            "pomo_focus": 25,
            "pomo_short": 5,
            "pomo_long": 15,
            "pomo_cycles": 4,
            "custom_minutes": 45
        })

    return jsonify(dict(row))


@app.route("/api/timer/settings", methods=["PUT"])
def save_timer_settings():
    """Menyimpan preferensi mode & durasi timer ke akun pengguna."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)

    preferred_mode = (data.get("preferred_mode") or "pomodoro").strip().lower()
    if preferred_mode not in ("pomodoro", "custom", "stopwatch"):
        preferred_mode = "pomodoro"

    def _clamp(val, min_v, max_v, fallback):
        try:
            num = int(val)
            return max(min_v, min(max_v, num))
        except (TypeError, ValueError):
            return fallback

    pomo_focus = _clamp(data.get("pomo_focus"), 1, 120, 25)
    pomo_short = _clamp(data.get("pomo_short"), 1, 60, 5)
    pomo_long = _clamp(data.get("pomo_long"), 1, 60, 15)
    pomo_cycles = _clamp(data.get("pomo_cycles"), 2, 10, 4)
    custom_minutes = _clamp(data.get("custom_minutes"), 5, 180, 45)

    conn = get_db_connection()
    conn.execute("""
        INSERT INTO user_timer_settings (
            user_id, preferred_mode, pomo_focus, pomo_short, pomo_long, pomo_cycles, custom_minutes, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            preferred_mode = excluded.preferred_mode,
            pomo_focus = excluded.pomo_focus,
            pomo_short = excluded.pomo_short,
            pomo_long = excluded.pomo_long,
            pomo_cycles = excluded.pomo_cycles,
            custom_minutes = excluded.custom_minutes,
            updated_at = CURRENT_TIMESTAMP
    """, (user_id, preferred_mode, pomo_focus, pomo_short, pomo_long, pomo_cycles, custom_minutes))
    conn.commit()
    conn.close()

    return jsonify({
        "preferred_mode": preferred_mode,
        "pomo_focus": pomo_focus,
        "pomo_short": pomo_short,
        "pomo_long": pomo_long,
        "pomo_cycles": pomo_cycles,
        "custom_minutes": custom_minutes
    })


# ==========================================
# ENDPOINT PROGRESS, STATISTIK & ACHIEVEMENT
# ==========================================

@app.route("/api/progress", methods=["GET"])
def get_progress():
    """Mengambil statistik fokus (weekly/monthly), konsistensi 7 hari, dan daftar achievement."""
    user_id = get_request_user_id()
    range_mode = request.args.get("range", "weekly").lower()
    if range_mode not in ("weekly", "monthly"):
        range_mode = "weekly"

    conn = get_db_connection()

    user_row = conn.execute(
        "SELECT current_streak, last_study_date FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    current_streak = user_row["current_streak"] if user_row and user_row["current_streak"] else 0

    # Data konsistensi minggu berjalan (Senin - Minggu)
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday())
    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    week_rows = conn.execute("""
        SELECT date(started_at, 'localtime') AS study_day,
               COUNT(*) AS sessions,
               COALESCE(SUM(duration_minutes), 0) AS minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed'
          AND date(started_at, 'localtime') >= ?
          AND date(started_at, 'localtime') <= ?
        GROUP BY study_day
    """, (user_id, monday.isoformat(), (monday + timedelta(days=6)).isoformat())).fetchall()

    week_map = {r["study_day"]: {"sessions": r["sessions"], "minutes": r["minutes"]} for r in week_rows}
    week_consistency = []
    for i in range(7):
        d = monday + timedelta(days=i)
        d_str = d.isoformat()
        info = week_map.get(d_str, {"sessions": 0, "minutes": 0})
        week_consistency.append({
            "day": day_labels[i],
            "date": d_str,
            "sessions": info["sessions"],
            "minutes": info["minutes"],
            "studied": info["sessions"] > 0
        })

    # Data chart sesuai range (weekly = 7 hari minggu ini, monthly = 4 minggu terakhir)
    if range_mode == "weekly":
        chart_bars = [
            {"label": item["day"], "minutes": item["minutes"], "sessions": item["sessions"]}
            for item in week_consistency
        ]
        range_minutes = sum(item["minutes"] for item in week_consistency)
        range_sessions = sum(item["sessions"] for item in week_consistency)
    else:
        start_28 = today - timedelta(days=27)
        month_rows = conn.execute("""
            SELECT date(started_at, 'localtime') AS study_day,
                   COUNT(*) AS sessions,
                   COALESCE(SUM(duration_minutes), 0) AS minutes
            FROM focus_sessions
            WHERE user_id = ? AND status = 'completed'
              AND date(started_at, 'localtime') >= ?
            GROUP BY study_day
        """, (user_id, start_28.isoformat())).fetchall()
        month_map = {r["study_day"]: {"sessions": r["sessions"], "minutes": r["minutes"]} for r in month_rows}

        chart_bars = []
        range_minutes = 0
        range_sessions = 0
        for w in range(4):
            w_start = start_28 + timedelta(days=w * 7)
            w_mins = 0
            w_sess = 0
            for d_off in range(7):
                ds = (w_start + timedelta(days=d_off)).isoformat()
                if ds in month_map:
                    w_mins += month_map[ds]["minutes"]
                    w_sess += month_map[ds]["sessions"]
            range_minutes += w_mins
            range_sessions += w_sess
            chart_bars.append({
                "label": f"W{w + 1}",
                "minutes": w_mins,
                "sessions": w_sess
            })

    # Total sepanjang waktu untuk kalkulasi Achievement
    lifetime_row = conn.execute("""
        SELECT COUNT(*) AS total_sessions,
               COALESCE(SUM(duration_minutes), 0) AS total_minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed'
    """, (user_id,)).fetchone()

    goals_row = conn.execute("""
        SELECT COUNT(*) AS total_goals,
               SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS done_goals
        FROM goals
        WHERE user_id = ?
    """, (user_id,)).fetchone()
    conn.close()

    total_sessions_all = lifetime_row["total_sessions"] if lifetime_row else 0
    total_minutes_all = lifetime_row["total_minutes"] if lifetime_row else 0
    total_goals_all = goals_row["total_goals"] if goals_row and goals_row["total_goals"] else 0
    done_goals_all = goals_row["done_goals"] if goals_row and goals_row["done_goals"] else 0

    def _make_ach(ach_id, title, desc, current, target):
        pct = min(100, round((current / target) * 100)) if target > 0 else 0
        return {
            "id": ach_id,
            "title": title,
            "description": desc,
            "current": min(current, target),
            "target": target,
            "percent": pct,
            "unlocked": current >= target
        }

    achievements = [
        _make_ach("first_focus", "First Focus", "Selesaikan 1 sesi fokus pertamamu", total_sessions_all, 1),
        _make_ach("focus_hour", "Focus Explorer", "Kumpulkan 60 menit total belajar", total_minutes_all, 60),
        _make_ach("streak_3", "Consistency Starter", "Capai streak belajar 3 hari berturut-turut", current_streak, 3),
        _make_ach("goal_5", "Goal Crusher", "Selesaikan 5 target belajar", done_goals_all, 5),
        _make_ach("deep_10", "Deep Work Master", "Selesaikan 10 sesi fokus", total_sessions_all, 10),
    ]

    return jsonify({
        "range": range_mode,
        "summary": {
            "total_minutes": range_minutes,
            "total_sessions": range_sessions,
            "current_streak": current_streak,
            "done_goals": done_goals_all,
            "total_goals": total_goals_all
        },
        "chart": chart_bars,
        "week_consistency": week_consistency,
        "achievements": achievements
    })


# ==========================================
# ENDPOINT VIRTUAL STUDY ROOM
# ==========================================

def _generate_access_code(length=6):
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


@app.route("/api/rooms", methods=["GET"])
def get_rooms():
    """Mengambil daftar study room (ala YPT: daftar anggota hanya terbuka untuk room yang diikuti)."""
    user_id = get_request_user_id()
    query = (request.args.get("q") or "").strip().lower()
    joined_only = request.args.get("joined_only", "0").strip().lower() in ("1", "true", "yes")

    conn = get_db_connection()
    rows = conn.execute("""
        SELECT r.id, r.name, r.topic, r.room_type, r.access_code, r.max_members, r.created_by,
               u.username AS host_name,
               (SELECT COUNT(*) FROM room_members rm WHERE rm.room_id = r.id) AS member_count,
               (SELECT COUNT(DISTINCT rm.user_id)
                FROM room_members rm
                JOIN focus_sessions fs ON fs.user_id = rm.user_id AND fs.status = 'running'
                WHERE rm.room_id = r.id) AS focusing_count,
               EXISTS(SELECT 1 FROM room_members rm WHERE rm.room_id = r.id AND rm.user_id = ?) AS is_member
        FROM study_rooms r
        JOIN users u ON r.created_by = u.id
        WHERE r.room_type = 'public'
           OR r.created_by = ?
           OR EXISTS(SELECT 1 FROM room_members rm WHERE rm.room_id = r.id AND rm.user_id = ?)
        ORDER BY is_member DESC, focusing_count DESC, r.id ASC
    """, (user_id, user_id, user_id)).fetchall()

    rooms = []
    for row in rows:
        item = dict(row)
        item["is_member"] = bool(item["is_member"])
        if joined_only and not item["is_member"]:
            continue
        if query and query not in item["name"].lower() and query not in item["topic"].lower():
            continue

        if item["is_member"]:
            members = conn.execute("""
                SELECT u.id, u.username, rm.current_activity,
                       EXISTS(SELECT 1 FROM focus_sessions fs WHERE fs.user_id = u.id AND fs.status = 'running') AS is_focusing_now
                FROM room_members rm
                JOIN users u ON rm.user_id = u.id
                WHERE rm.room_id = ?
                ORDER BY is_focusing_now DESC, rm.joined_at ASC
            """, (item["id"],)).fetchall()
            item["members"] = [
                {**dict(m), "is_focusing_now": bool(m["is_focusing_now"])}
                for m in members
            ]
        else:
            item["members"] = []

        rooms.append(item)

    conn.close()
    return jsonify({"rooms": rooms})


@app.route("/api/rooms/<int:room_id>", methods=["GET"])
def get_room_detail(room_id):
    """Mengambil detail room ala YPT: terkunci sebelum Join, terbuka penuh setelah Join."""
    user_id = get_request_user_id()
    today_str = datetime.now().strftime("%Y-%m-%d")

    conn = get_db_connection()
    room = conn.execute("""
        SELECT r.id, r.name, r.topic, r.room_type, r.access_code, r.max_members, r.created_by,
               u.username AS host_name,
               (SELECT COUNT(*) FROM room_members rm WHERE rm.room_id = r.id) AS member_count,
               (SELECT COUNT(DISTINCT rm.user_id)
                FROM room_members rm
                JOIN focus_sessions fs ON fs.user_id = rm.user_id AND fs.status = 'running'
                WHERE rm.room_id = r.id) AS focusing_count,
               EXISTS(SELECT 1 FROM room_members rm WHERE rm.room_id = r.id AND rm.user_id = ?) AS is_member
        FROM study_rooms r
        JOIN users u ON r.created_by = u.id
        WHERE r.id = ?
    """, (user_id, room_id)).fetchone()

    if not room:
        conn.close()
        return jsonify({"error": "Study room tidak ditemukan."}), 404

    room_dict = dict(room)
    room_dict["is_member"] = bool(room_dict["is_member"])
    if room_dict["room_type"] == "private" and not room_dict["is_member"] and room_dict["created_by"] != user_id:
        conn.close()
        return jsonify({"error": "Akses ditolak untuk private room ini."}), 403

    # Ala YPT: jika belum join, sembunyikan detail anggota & durasi belajarnya
    if not room_dict["is_member"]:
        conn.close()
        room_dict["locked"] = True
        room_dict["total_room_minutes_today"] = 0
        room_dict["members"] = []
        return jsonify(room_dict)

    member_rows = conn.execute("""
        SELECT u.id, u.username, u.current_streak, u.avatar_url, rm.current_activity,
               COALESCE((
                   SELECT SUM(fs.duration_minutes)
                   FROM focus_sessions fs
                   WHERE fs.user_id = u.id
                     AND fs.status = 'completed'
                     AND date(fs.started_at, 'localtime') = ?
               ), 0) AS today_minutes,
               COALESCE((
                   SELECT COUNT(*)
                   FROM focus_sessions fs
                   WHERE fs.user_id = u.id
                     AND fs.status = 'completed'
                     AND date(fs.started_at, 'localtime') = ?
               ), 0) AS today_sessions,
               EXISTS(
                   SELECT 1 FROM focus_sessions fs
                   WHERE fs.user_id = u.id AND fs.status = 'running'
               ) AS is_focusing_now
        FROM room_members rm
        JOIN users u ON rm.user_id = u.id
        WHERE rm.room_id = ?
        ORDER BY is_focusing_now DESC, today_minutes DESC, u.username ASC
    """, (today_str, today_str, room_id)).fetchall()
    conn.close()

    members = []
    total_room_minutes = 0
    for m in member_rows:
        md = dict(m)
        md["is_focusing_now"] = bool(md["is_focusing_now"])
        md["avatar_url"] = md["avatar_url"] or ""
        total_room_minutes += md["today_minutes"] or 0
        members.append(md)

    room_dict["locked"] = False
    room_dict["member_count"] = len(members)
    room_dict["total_room_minutes_today"] = total_room_minutes
    room_dict["members"] = members
    return jsonify(room_dict)


@app.route("/api/rooms", methods=["POST"])
def create_room():
    """Membuat Virtual Study Room baru (public atau private)."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    name = (data.get("name") or "").strip()
    topic = (data.get("topic") or "").strip()
    room_type = (data.get("room_type") or "public").strip().lower()

    if not name or not topic:
        return jsonify({"error": "Nama room dan topik belajar wajib diisi."}), 400

    if room_type not in ("public", "private"):
        room_type = "public"

    try:
        max_members = int(data.get("max_members", 10))
        max_members = max(2, min(50, max_members))
    except (TypeError, ValueError):
        max_members = 10

    access_code = _generate_access_code() if room_type == "private" else None

    conn = get_db_connection()
    room_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM study_rooms WHERE created_by = ?",
        (user_id,)
    ).fetchone()["cnt"]
    if room_cnt >= MAX_ROOMS_PER_USER:
        conn.close()
        return jsonify({"error": f"Maksimal {MAX_ROOMS_PER_USER} study room buatan sendiri per akun."}), 400

    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO study_rooms (name, topic, room_type, access_code, max_members, created_by)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (name, topic, room_type, access_code, max_members, user_id))
    room_id = cursor.lastrowid

    # Pembuat room otomatis bergabung
    cursor.execute("""
        INSERT OR IGNORE INTO room_members (room_id, user_id, current_activity)
        VALUES (?, ?, ?)
    """, (room_id, user_id, f"Belajar {topic}"))
    conn.commit()
    conn.close()

    return jsonify({
        "id": room_id,
        "name": name,
        "topic": topic,
        "room_type": room_type,
        "access_code": access_code,
        "max_members": max_members
    }), 201


@app.route("/api/rooms/join", methods=["POST"])
def join_room():
    """Bergabung ke study room via room_id (public) atau access_code (private)."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    room_id = data.get("room_id")
    access_code = (data.get("access_code") or "").strip().upper()
    activity = (data.get("current_activity") or "Sedang fokus belajar").strip()

    conn = get_db_connection()
    if access_code:
        room = conn.execute(
            "SELECT * FROM study_rooms WHERE UPPER(access_code) = ?",
            (access_code,)
        ).fetchone()
    elif room_id:
        room = conn.execute(
            "SELECT * FROM study_rooms WHERE id = ?",
            (room_id,)
        ).fetchone()
    else:
        conn.close()
        return jsonify({"error": "Masukkan room_id atau kode akses room."}), 400

    if not room:
        conn.close()
        return jsonify({"error": "Study room tidak ditemukan."}), 404

    if room["room_type"] == "private" and not access_code and room["created_by"] != user_id:
        conn.close()
        return jsonify({"error": "Room ini bersifat private. Gunakan kode akses untuk bergabung."}), 403

    existing = conn.execute(
        "SELECT id FROM room_members WHERE room_id = ? AND user_id = ?",
        (room["id"], user_id)
    ).fetchone()

    if not existing:
        count_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM room_members WHERE room_id = ?",
            (room["id"],)
        ).fetchone()
        if count_row["cnt"] >= room["max_members"]:
            conn.close()
            return jsonify({"error": "Study room sudah penuh."}), 409

        conn.execute("""
            INSERT INTO room_members (room_id, user_id, current_activity)
            VALUES (?, ?, ?)
        """, (room["id"], user_id, activity))
        conn.commit()

    conn.close()
    return jsonify({"message": f"Berhasil bergabung ke room {room['name']}!", "room_id": room["id"]})


@app.route("/api/rooms/<int:room_id>/leave", methods=["POST"])
def leave_room(room_id):
    """Keluar dari study room."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    conn.execute(
        "DELETE FROM room_members WHERE room_id = ? AND user_id = ?",
        (room_id, user_id)
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Berhasil keluar dari room.", "room_id": room_id})


# ==========================================
# ENDPOINT WEEKLY CHALLENGES
# ==========================================

@app.route("/api/challenges", methods=["GET"])
def get_challenges():
    """Mengambil daftar Weekly Challenges beserta progres minggu ini."""
    user_id = get_request_user_id()
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday())

    conn = get_db_connection()
    session_stats = conn.execute("""
        SELECT COUNT(*) AS sessions,
               COALESCE(SUM(duration_minutes), 0) AS minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed'
          AND date(started_at, 'localtime') >= ?
    """, (user_id, monday.isoformat())).fetchone()

    goal_stats = conn.execute("""
        SELECT COUNT(*) AS done_goals
        FROM goals
        WHERE user_id = ? AND status = 'done'
    """, (user_id,)).fetchone()

    rows = conn.execute("""
        SELECT c.id, c.title, c.description, c.metric, c.target_value, c.reward_label,
               EXISTS(SELECT 1 FROM user_challenges uc WHERE uc.challenge_id = c.id AND uc.user_id = ?) AS joined
        FROM challenges c
        ORDER BY c.id ASC
    """, (user_id,)).fetchall()
    conn.close()

    metric_values = {
        "sessions": session_stats["sessions"] if session_stats else 0,
        "minutes": session_stats["minutes"] if session_stats else 0,
        "goals": goal_stats["done_goals"] if goal_stats else 0,
    }

    challenges_list = []
    for row in rows:
        item = dict(row)
        current = metric_values.get(item["metric"], 0)
        target = item["target_value"]
        pct = min(100, round((current / target) * 100)) if target > 0 else 0
        item["joined"] = bool(item["joined"])
        item["current"] = min(current, target)
        item["percent"] = pct
        item["completed"] = current >= target
        challenges_list.append(item)

    return jsonify({"challenges": challenges_list})


@app.route("/api/challenges/<int:challenge_id>/join", methods=["POST"])
def join_challenge(challenge_id):
    """Mendaftarkan pengguna ke salah satu Weekly Challenge."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    challenge = conn.execute(
        "SELECT id, title FROM challenges WHERE id = ?",
        (challenge_id,)
    ).fetchone()

    if not challenge:
        conn.close()
        return jsonify({"error": "Challenge tidak ditemukan."}), 404

    conn.execute(
        "INSERT OR IGNORE INTO user_challenges (user_id, challenge_id) VALUES (?, ?)",
        (user_id, challenge_id)
    )
    conn.commit()
    conn.close()
    return jsonify({"message": f"Berhasil mengikuti challenge '{challenge['title']}'!", "challenge_id": challenge_id})


# ==========================================
# ENDPOINT SOCIAL & PERTEMANAN (FRIENDS)
# ==========================================

@app.route("/api/social", methods=["GET"])
def get_social():
    """Mengambil daftar teman (Online/Offline), permintaan pertemanan masuk, dan saran teman."""
    user_id = get_request_user_id()
    query = (request.args.get("q") or "").strip().lower()

    conn = get_db_connection()

    # 0. Profil sendiri (untuk menampilkan kode unik 4 karakter di halaman Social)
    me_row = conn.execute(
        "SELECT id, username, avatar_url, friend_code FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    my_profile = {
        "user_id": me_row["id"],
        "username": me_row["username"],
        "avatar_url": me_row["avatar_url"] or "",
        "friend_code": me_row["friend_code"] or ""
    } if me_row else None

    def _matches_query(username_val, code_val):
        if not query:
            return True
        clean_q = query.lstrip("#").lower()
        return clean_q in (username_val or "").lower() or clean_q in (code_val or "").lower()

    # 1. Teman yang sudah accepted (ala YPT: status aktif HANYA jika sedang fokus timer)
    today_str = datetime.now().strftime("%Y-%m-%d")
    friend_rows = conn.execute("""
        SELECT u.id, u.username, u.current_streak, u.avatar_url, u.friend_code,
               COALESCE((
                   SELECT SUM(fs.duration_minutes)
                   FROM focus_sessions fs
                   WHERE fs.user_id = u.id
                     AND fs.status = 'completed'
                     AND date(fs.started_at, 'localtime') = ?
               ), 0) AS today_minutes,
               EXISTS(SELECT 1 FROM focus_sessions fs WHERE fs.user_id = u.id AND fs.status = 'running') AS in_focus
        FROM friendships f
        JOIN users u ON (
            (f.requester_id = ? AND u.id = f.addressee_id)
            OR (f.addressee_id = ? AND u.id = f.requester_id)
        )
        WHERE f.status = 'accepted'
        ORDER BY in_focus DESC, today_minutes DESC, u.username ASC
    """, (today_str, user_id, user_id)).fetchall()

    focusing_friends = []
    other_friends = []
    for row in friend_rows:
        item = dict(row)
        if not _matches_query(item["username"], item["friend_code"]):
            continue
        is_focusing = bool(item["in_focus"])
        if is_focusing:
            focusing_friends.append({
                "id": item["id"],
                "username": item["username"],
                "avatar_url": item["avatar_url"] or "",
                "friend_code": item["friend_code"] or "",
                "current_streak": item["current_streak"] or 0,
                "today_minutes": item["today_minutes"] or 0,
                "status_text": "Sedang fokus"
            })
        else:
            other_friends.append({
                "id": item["id"],
                "username": item["username"],
                "avatar_url": item["avatar_url"] or "",
                "friend_code": item["friend_code"] or "",
                "current_streak": item["current_streak"] or 0,
                "today_minutes": item["today_minutes"] or 0,
                "status_text": f"Streak {item['current_streak'] or 0} hari"
            })

    # 2. Permintaan pertemanan masuk (pending)
    req_rows = conn.execute("""
        SELECT f.id AS friendship_id, u.id AS user_id, u.username, u.current_streak, u.avatar_url, u.friend_code
        FROM friendships f
        JOIN users u ON u.id = f.requester_id
        WHERE f.addressee_id = ? AND f.status = 'pending'
        ORDER BY f.created_at DESC
    """, (user_id,)).fetchall()
    incoming_requests = [
        dict(r) for r in req_rows
        if _matches_query(r["username"], r["friend_code"])
    ]

    # 3. Pengguna lain yang belum berteman (Discover)
    discover_rows = conn.execute("""
        SELECT u.id, u.username, u.current_streak, u.avatar_url, u.friend_code
        FROM users u
        WHERE u.id != ?
          AND NOT EXISTS (
              SELECT 1 FROM friendships f
              WHERE ((f.requester_id = ? AND f.addressee_id = u.id)
                  OR (f.addressee_id = ? AND f.requester_id = u.id))
                AND f.status IN ('accepted', 'pending')
          )
        ORDER BY u.username ASC
        LIMIT 20
    """, (user_id, user_id, user_id)).fetchall()
    discover = [
        dict(r) for r in discover_rows
        if _matches_query(r["username"], r["friend_code"])
    ]

    conn.close()
    return jsonify({
        "my_profile": my_profile,
        "focusing_friends": focusing_friends,
        "other_friends": other_friends,
        "incoming_requests": incoming_requests,
        "discover": discover
    })


@app.route("/api/friends/request", methods=["POST"])
def send_friend_request():
    """Mengirim permintaan pertemanan ke pengguna lain."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    target_id = data.get("target_user_id")

    if not target_id:
        return jsonify({"error": "ID pengguna tujuan wajib diisi."}), 400

    try:
        target_id = int(target_id)
    except (TypeError, ValueError):
        return jsonify({"error": "ID pengguna tujuan tidak valid."}), 400

    if target_id == user_id:
        return jsonify({"error": "Tidak bisa menambahkan diri sendiri sebagai teman."}), 400

    conn = get_db_connection()
    target = conn.execute("SELECT id, username FROM users WHERE id = ?", (target_id,)).fetchone()
    if not target:
        conn.close()
        return jsonify({"error": "Pengguna tidak ditemukan."}), 404

    existing = conn.execute("""
        SELECT id, status FROM friendships
        WHERE (requester_id = ? AND addressee_id = ?)
           OR (requester_id = ? AND addressee_id = ?)
    """, (user_id, target_id, target_id, user_id)).fetchone()

    if existing:
        if existing["status"] == "accepted":
            conn.close()
            return jsonify({"error": "Kalian sudah berteman."}), 409
        if existing["status"] == "pending":
            conn.close()
            return jsonify({"error": "Permintaan pertemanan sudah terkirim."}), 409
        conn.execute(
            "UPDATE friendships SET requester_id = ?, addressee_id = ?, status = 'pending' WHERE id = ?",
            (user_id, target_id, existing["id"])
        )
    else:
        conn.execute(
            "INSERT INTO friendships (requester_id, addressee_id, status) VALUES (?, ?, 'pending')",
            (user_id, target_id)
        )

    conn.commit()
    conn.close()
    return jsonify({"message": f"Permintaan pertemanan dikirim ke {target['username']}!"}), 201


@app.route("/api/friends/<int:friendship_id>", methods=["PATCH"])
def respond_friend_request(friendship_id):
    """Menerima ('accept') atau menolak ('reject') permintaan pertemanan masuk."""
    data = request.get_json(silent=True) or {}
    user_id = get_request_user_id(data)
    action = (data.get("action") or "").strip().lower()

    if action not in ("accept", "reject"):
        return jsonify({"error": "Action harus 'accept' atau 'reject'."}), 400

    new_status = "accepted" if action == "accept" else "rejected"
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE friendships
        SET status = ?
        WHERE id = ? AND addressee_id = ? AND status = 'pending'
    """, (new_status, friendship_id, user_id))
    conn.commit()
    updated = cursor.rowcount
    conn.close()

    if updated == 0:
        return jsonify({"error": "Permintaan pertemanan tidak ditemukan."}), 404

    return jsonify({"id": friendship_id, "status": new_status})


# ==========================================
# ENDPOINT AI STUDY SUMMARY (OLLAMA LOKAL + FALLBACK)
# ==========================================

def _collect_study_metrics(conn, user_id):
    """Mengumpulkan parameter belajar sederhana milik pengguna untuk ringkasan AI."""
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday())

    user_row = conn.execute(
        "SELECT username, current_streak FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    username = user_row["username"] if user_row else "User"
    streak = (user_row["current_streak"] or 0) if user_row else 0

    week_row = conn.execute("""
        SELECT COUNT(*) AS sessions,
               COALESCE(SUM(duration_minutes), 0) AS minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed'
          AND date(started_at, 'localtime') >= ?
    """, (user_id, monday.isoformat())).fetchone()

    today_row = conn.execute("""
        SELECT COALESCE(SUM(duration_minutes), 0) AS minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed'
          AND date(started_at, 'localtime') = ?
    """, (user_id, today.isoformat())).fetchone()

    goals_row = conn.execute("""
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS done
        FROM goals
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    pending_course = conn.execute("""
        SELECT c.name, COUNT(g.id) AS pending_cnt
        FROM goals g
        JOIN courses c ON g.course_id = c.id
        WHERE g.user_id = ? AND g.status != 'done'
        GROUP BY c.id
        ORDER BY pending_cnt DESC
        LIMIT 1
    """, (user_id,)).fetchone()

    return {
        "username": username,
        "streak": streak,
        "today_minutes": today_row["minutes"] if today_row else 0,
        "week_minutes": week_row["minutes"] if week_row else 0,
        "week_sessions": week_row["sessions"] if week_row else 0,
        "total_goals": goals_row["total"] if goals_row and goals_row["total"] else 0,
        "done_goals": goals_row["done"] if goals_row and goals_row["done"] else 0,
        "top_pending_course": pending_course["name"] if pending_course else None,
        "top_pending_count": pending_course["pending_cnt"] if pending_course else 0,
    }


def _clean_summary_punctuation(text):
    """Mengganti tanda pisah panjang (— / – / --) menjadi koma agar lebih natural dan ringan."""
    cleaned = text.replace(" — ", ", ").replace("—", ", ").replace(" – ", ", ").replace("–", ", ").replace(" -- ", ", ").replace("--", ", ")
    while ", ," in cleaned or ",," in cleaned:
        cleaned = cleaned.replace(", ,", ",").replace(",,", ",")
    return " ".join(cleaned.split()).strip()


def _generate_fallback_summary(m):
    """Ringkasan singkat, hangat, dan variatif berbasis skenario (tanpa menyebut angka task tersisa)."""
    name = m["username"]
    week_mins = m["week_minutes"]
    today_mins = m["today_minutes"]
    streak = m["streak"]
    done_goals = m["done_goals"]
    total_goals = m["total_goals"]
    pending_course = m["top_pending_course"]

    # Skenario 1: Semua target sudah selesai
    if total_goals > 0 and done_goals == total_goals:
        options = [
            f"Keren, {name}, semua target belajarmu sudah tuntas, boleh tarik napas dan istirahat sejenak dulu.",
            f"Mantap, {name}, daftar targetmu sudah beres semua, nikmati waktu istirahatmu sebelum mulai target baru.",
        ]
        return _clean_summary_punctuation(random.choice(options))

    # Skenario 2: Ada target aktif di suatu mata kuliah, belum fokus hari ini
    if pending_course and today_mins == 0:
        options = [
            f"Semangat mengerjakan, {name}, kamu bisa mulai mencicil materi {pending_course} pelan-pelan hari ini.",
            f"Yuk mulai langkah kecil hari ini, {name}, materi {pending_course} siap kamu cicil lewat satu sesi santai.",
            f"Hai {name}, semangat ya, coba buka satu sesi fokus singkat untuk mencicil {pending_course} hari ini.",
        ]
        return _clean_summary_punctuation(random.choice(options))

    # Skenario 3: Sudah fokus hari ini & masih ada target berjalan
    if pending_course and today_mins > 0:
        options = [
            f"Ritme belajarmu hari ini sudah bagus, {name}, pertahankan sambil mencicil {pending_course} pelan-pelan.",
            f"Mantap, {name}, kamu sudah mulai fokus hari ini, lanjutkan pelan-pelan di {pending_course} biar makin ringan.",
        ]
        return _clean_summary_punctuation(random.choice(options))

    # Skenario 4: Belum ada sesi fokus minggu ini
    if week_mins == 0:
        options = [
            f"Hai {name}, yuk mulai satu sesi fokus singkat hari ini untuk membuka ritme belajarmu.",
            f"Semangat belajar, {name}, satu sesi santai hari ini sudah cukup jadi langkah awal yang bagus.",
        ]
        return _clean_summary_punctuation(random.choice(options))

    # Skenario 5: Konsisten belajar (streak >= 2 atau fokus >= 60m)
    if streak >= 2 or week_mins >= 60:
        options = [
            f"Keren, {name}, konsistensi belajarmu minggu ini makin terasa solid, pertahankan ritme santai tapi rutin seperti ini.",
            f"Mantap, {name}, kebiasaan fokusmu minggu ini terus terjaga, lanjutkan perlahan tanpa perlu terburu-buru.",
        ]
        return _clean_summary_punctuation(random.choice(options))

    # Skenario 6: Baru mulai membangun momentum
    options = [
        f"Langkah awal yang bagus, {name}, kebiasaan kecil yang langsung dimulai jauh lebih berarti.",
        f"Semangat terus, {name}, jaga ritme belajarmu hari ini lewat sesi singkat yang nyaman.",
    ]
    return _clean_summary_punctuation(random.choice(options))


def _generate_ai_summary(metrics):
    """Menghasilkan ringkasan AI singkat via Ollama lokal (default qwen2.5:0.5b) dengan fallback otomatis."""
    ollama_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/generate").strip()
    ollama_model = os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b").strip()

    has_pending = bool(metrics["top_pending_course"])
    all_done = metrics["total_goals"] > 0 and metrics["done_goals"] == metrics["total_goals"]
    goal_state = (
        "semua target sudah selesai (boleh istirahat)"
        if all_done
        else (f"masih ada materi {metrics['top_pending_course']} untuk dicicil" if has_pending else "belum membuat target khusus")
    )

    prompt = (
        "Kamu adalah teman belajar yang hangat dan santai dalam Bahasa Indonesia. "
        "Tulis maksimal 2 kalimat sangat singkat (15-25 kata, tanpa bullet, tanpa tanda kurung, tanpa -- atau —, pakai koma saja). "
        "JANGAN sebutkan jumlah/angka sisa tugas. Kondisi mahasiswa:\n"
        f"- Nama: {metrics['username']}\n"
        f"- Sudah fokus hari ini: {'ya' if metrics['today_minutes'] > 0 else 'belum'}\n"
        f"- Konsistensi streak: {metrics['streak']} hari\n"
        f"- Kondisi target: {goal_state}\n"
        "Berikan semangat yang natural dan ringan."
    )

    payload = json.dumps({
        "model": ollama_model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "num_predict": 65,
            "temperature": 0.55
        }
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            ollama_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            text = _clean_summary_punctuation(body.get("response") or "")
            if text:
                return text, "ollama", ollama_model
    except Exception:
        pass

    return _generate_fallback_summary(metrics), "smart_fallback", "local-insight"


_OLLAMA_COOLDOWN_LOCK = threading.Lock()
_OLLAMA_LAST_CALL = {}


def _trigger_ollama_background(user_id, metrics):
    """Memanggil Ollama diam-diam di background thread jika cooldown 15 menit sudah lewat."""
    now = time.monotonic()
    with _OLLAMA_COOLDOWN_LOCK:
        last_ts = _OLLAMA_LAST_CALL.get(user_id, 0)
        if (now - last_ts) < AI_OLLAMA_COOLDOWN_SECONDS:
            return
        _OLLAMA_LAST_CALL[user_id] = now

    def _worker():
        summary_text, source, model_name = _generate_ai_summary(metrics)
        if source == "ollama":
            bg_conn = get_db_connection()
            _save_cached_summary(bg_conn, user_id, summary_text, source, model_name)
            bg_conn.close()

    threading.Thread(target=_worker, daemon=True).start()


def _get_or_build_summary(conn, user_id):
    """Mengembalikan ringkasan instan (<5 ms) dari cache atau skenario dasar, sambil menyegarkan Ollama di background."""
    cached = conn.execute(
        "SELECT summary_text, source, model_name, updated_at FROM ai_summaries WHERE user_id = ?",
        (user_id,)
    ).fetchone()
    if cached:
        return cached["summary_text"], cached["source"], cached["model_name"], True

    metrics = _collect_study_metrics(conn, user_id)
    instant_text = _generate_fallback_summary(metrics)
    _save_cached_summary(conn, user_id, instant_text, "smart_fallback", "local-insight")
    _trigger_ollama_background(user_id, metrics)
    return instant_text, "smart_fallback", "local-insight", False


def _save_cached_summary(conn, user_id, summary_text, source, model_name):
    conn.execute("""
        INSERT INTO ai_summaries (user_id, summary_text, source, model_name, updated_at)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            summary_text = excluded.summary_text,
            source = excluded.source,
            model_name = excluded.model_name,
            updated_at = CURRENT_TIMESTAMP
    """, (user_id, summary_text, source, model_name))
    conn.commit()


@app.route("/api/ai-summary", methods=["GET"])
def get_ai_summary():
    """Mengambil AI Study Summary secara instan (cache / skenario dasar + Ollama background cooldown 15m)."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    summary_text, source, model_name, is_cached = _get_or_build_summary(conn, user_id)
    conn.close()

    return jsonify({
        "summary": summary_text,
        "source": source,
        "model": model_name,
        "cached": is_cached
    })


@app.route("/api/ai-summary/refresh", methods=["POST"])
def refresh_ai_summary():
    """Membuat ulang AI Study Summary dari data terbaru pengguna."""
    user_id = get_request_user_id()
    conn = get_db_connection()
    metrics = _collect_study_metrics(conn, user_id)
    summary_text, source, model_name = _generate_ai_summary(metrics)
    _save_cached_summary(conn, user_id, summary_text, source, model_name)
    conn.close()

    return jsonify({
        "summary": summary_text,
        "source": source,
        "model": model_name,
        "cached": False
    })


@app.route("/api/home-bundle", methods=["GET"])
def get_home_bundle():
    """Menggabungkan data halaman Home (profil, courses, goals, konsistensi, teman, AI summary) dalam 1 request."""
    user_id = get_request_user_id()
    conn = get_db_connection()

    user_row = conn.execute(
        "SELECT id, username, email, current_streak, avatar_url, friend_code FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    if not user_row:
        conn.close()
        return jsonify({"error": "Pengguna tidak ditemukan."}), 404

    profile = {
        "user_id": user_row["id"],
        "username": user_row["username"],
        "email": user_row["email"],
        "current_streak": user_row["current_streak"] or 0,
        "avatar_url": user_row["avatar_url"] or "",
        "friend_code": user_row["friend_code"] or ""
    }

    courses = [dict(r) for r in conn.execute(
        "SELECT id, name FROM courses WHERE user_id = ? ORDER BY id DESC",
        (user_id,)
    ).fetchall()]

    goal_rows = conn.execute("""
        SELECT g.id, g.title, g.status, g.course_id, c.name AS course_name
        FROM goals g
        JOIN courses c ON g.course_id = c.id
        WHERE g.user_id = ?
        ORDER BY g.id DESC
    """, (user_id,)).fetchall()
    goals_list = [dict(r) for r in goal_rows]
    total_goals = len(goals_list)
    completed_goals = sum(1 for g in goals_list if g["status"] == "done")
    progress_percent = round((completed_goals / total_goals) * 100) if total_goals > 0 else 0

    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday())
    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    week_rows = conn.execute("""
        SELECT date(started_at, 'localtime') AS study_day,
               COUNT(*) AS sessions,
               COALESCE(SUM(duration_minutes), 0) AS minutes
        FROM focus_sessions
        WHERE user_id = ? AND status = 'completed'
          AND date(started_at, 'localtime') >= ?
          AND date(started_at, 'localtime') <= ?
        GROUP BY study_day
    """, (user_id, monday.isoformat(), (monday + timedelta(days=6)).isoformat())).fetchall()
    week_map = {r["study_day"]: {"sessions": r["sessions"], "minutes": r["minutes"]} for r in week_rows}
    week_consistency = []
    for i in range(7):
        d = monday + timedelta(days=i)
        d_str = d.isoformat()
        info = week_map.get(d_str, {"sessions": 0, "minutes": 0})
        week_consistency.append({
            "day": day_labels[i],
            "date": d_str,
            "sessions": info["sessions"],
            "minutes": info["minutes"],
            "studied": info["sessions"] > 0
        })

    friend_rows = conn.execute("""
        SELECT u.id, u.username, u.avatar_url,
               EXISTS(SELECT 1 FROM focus_sessions fs WHERE fs.user_id = u.id AND fs.status = 'running') AS is_focusing
        FROM friendships f
        JOIN users u ON (
            (f.requester_id = ? AND u.id = f.addressee_id)
            OR (f.addressee_id = ? AND u.id = f.requester_id)
        )
        WHERE f.status = 'accepted'
        ORDER BY is_focusing DESC, u.username ASC
    """, (user_id, user_id)).fetchall()
    friends = [
        {
            "id": r["id"],
            "username": r["username"],
            "avatar_url": r["avatar_url"] or "",
            "is_online": bool(r["is_focusing"]),
            "is_focusing": bool(r["is_focusing"])
        }
        for r in friend_rows
    ]

    ai_summary, _src, _mdl, _cached = _get_or_build_summary(conn, user_id)

    conn.close()
    return jsonify({
        "profile": profile,
        "courses": courses,
        "goals_summary": {
            "total": total_goals,
            "completed": completed_goals,
            "progress_percent": progress_percent
        },
        "goals": goals_list,
        "week_consistency": week_consistency,
        "friends": friends,
        "ai_summary": ai_summary
    })


@app.route("/internal/active-users", methods=["GET"])
def internal_active_users():
    """Monitoring pengunjung aktif dalam 5 menit terakhir (hanya bisa diakses langsung dari 127.0.0.1)."""
    if request.remote_addr not in ("127.0.0.1", "::1") or request.headers.get("X-Forwarded-For"):
        return jsonify({"error": "Forbidden"}), 403

    try:
        window_minutes = max(1, min(60, int(request.args.get("minutes", 5))))
    except (TypeError, ValueError):
        window_minutes = 5

    now_ts = time.time()
    cutoff = now_ts - (window_minutes * 60)
    prune_cutoff = now_ts - 1800  # Bersihkan entri > 30 menit agar RAM tetap kecil

    active = []
    with _ACTIVE_LOCK:
        stale_keys = [k for k, v in _ACTIVE_VISITORS.items() if v["last_seen_ts"] < prune_cutoff]
        for k in stale_keys:
            del _ACTIVE_VISITORS[k]

        for v in _ACTIVE_VISITORS.values():
            if v["last_seen_ts"] >= cutoff:
                active.append({
                    "username": v["username"],
                    "user_id": v["user_id"],
                    "ip": v["ip"],
                    "last_path": v["last_path"],
                    "last_seen": v["last_seen"],
                    "seconds_ago": int(now_ts - v["last_seen_ts"]),
                })

    active.sort(key=lambda x: x["seconds_ago"])
    return jsonify({
        "window_minutes": window_minutes,
        "active_count": len(active),
        "visitors": active,
    })


def _get_local_ip():
    """Mendeteksi alamat IPv4 lokal (Wi-Fi/LAN) agar mudah dibuka dari HP di jaringan yang sama."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    local_ip = _get_local_ip()
    debug_mode = os.environ.get("FLASK_DEBUG", "0").strip().lower() in ("1", "true", "yes")

    if debug_mode:
        if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
            print(f"\n  KawanFokus (Mode Development) berjalan di:")
            print(f"  - Laptop : http://127.0.0.1:{port}")
            print(f"  - HP/LAN : http://{local_ip}:{port}\n")
        app.run(host="0.0.0.0", port=port, debug=True)
    else:
        from waitress import serve
        print(f"\n  KawanFokus (Waitress Multi-Thread) berjalan di:")
        print(f"  - Laptop : http://127.0.0.1:{port}")
        print(f"  - HP/LAN : http://{local_ip}:{port}  (pastikan HP di Wi-Fi yang sama)\n")
        serve(app, host="0.0.0.0", port=port, threads=8)
