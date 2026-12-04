from datetime import datetime, timedelta, timezone
import os
import secrets
import socket
import string
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash
import sqlite3
from database import get_db_connection, init_db

app = Flask(__name__)
CORS(app)

# Pastikan tabel database tersedia setiap kali aplikasi dijalankan
init_db()

# Fallback akun demo (id = 1) agar endpoint lama tetap berjalan tanpa parameter user_id
DEMO_USER_ID = 1


def get_request_user_id(data=None):
    """Mengambil user_id dari query param, header X-User-Id, atau JSON body; fallback ke DEMO_USER_ID."""
    user_id = request.args.get("user_id", type=int)
    if user_id:
        return user_id

    header_uid = request.headers.get("X-User-Id")
    if header_uid and header_uid.isdigit():
        return int(header_uid)

    if isinstance(data, dict) and data.get("user_id"):
        try:
            return int(data.get("user_id"))
        except (TypeError, ValueError):
            pass

    return DEMO_USER_ID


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
    """Mendaftarkan pengguna baru ke tabel users."""
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or data.get("fullname") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not username or not email or not password:
        return jsonify({"error": "Nama lengkap, email, dan kata sandi wajib diisi."}), 400

    if len(password) < 8:
        return jsonify({"error": "Kata sandi minimal 8 karakter."}), 400

    password_hash = generate_password_hash(password)

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username, email, password_hash)
        )
        conn.commit()
        user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Email atau nama pengguna sudah terdaftar."}), 409
    conn.close()

    return jsonify({
        "message": "Registrasi berhasil!",
        "user": {
            "user_id": user_id,
            "username": username,
            "email": email
        }
    }), 201


@app.route("/api/login", methods=["POST"])
def login():
    """Memverifikasi kredensial pengguna dari tabel users."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email dan kata sandi wajib diisi."}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, username, email, password_hash, current_streak FROM users WHERE LOWER(email) = ?",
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

    return jsonify({
        "message": "Login berhasil!",
        "user": {
            "user_id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "current_streak": user["current_streak"]
        }
    }), 200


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

    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO goals (user_id, course_id, title, status) VALUES (?, ?, ?, 'todo')",
        (user_id, course_id, title)
    )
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
    conn.commit()
    updated = cursor.rowcount
    conn.close()

    if updated == 0:
        return jsonify({"error": "Target belajar tidak ditemukan."}), 404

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
    """Mengambil daftar public study room dan private room yang diikuti pengguna."""
    user_id = get_request_user_id()
    query = (request.args.get("q") or "").strip().lower()

    conn = get_db_connection()
    rows = conn.execute("""
        SELECT r.id, r.name, r.topic, r.room_type, r.access_code, r.max_members, r.created_by,
               u.username AS host_name,
               (SELECT COUNT(*) FROM room_members rm WHERE rm.room_id = r.id) AS member_count,
               EXISTS(SELECT 1 FROM room_members rm WHERE rm.room_id = r.id AND rm.user_id = ?) AS is_member
        FROM study_rooms r
        JOIN users u ON r.created_by = u.id
        WHERE r.room_type = 'public'
           OR r.created_by = ?
           OR EXISTS(SELECT 1 FROM room_members rm WHERE rm.room_id = r.id AND rm.user_id = ?)
        ORDER BY is_member DESC, r.id ASC
    """, (user_id, user_id, user_id)).fetchall()

    rooms = []
    for row in rows:
        item = dict(row)
        item["is_member"] = bool(item["is_member"])
        if query and query not in item["name"].lower() and query not in item["topic"].lower():
            continue

        members = conn.execute("""
            SELECT u.id, u.username, rm.current_activity
            FROM room_members rm
            JOIN users u ON rm.user_id = u.id
            WHERE rm.room_id = ?
            ORDER BY rm.joined_at ASC
        """, (item["id"],)).fetchall()
        item["members"] = [dict(m) for m in members]
        rooms.append(item)

    conn.close()
    return jsonify({"rooms": rooms})


@app.route("/api/rooms/<int:room_id>", methods=["GET"])
def get_room_detail(room_id):
    """Mengambil detail room beserta total fokus hari ini (semua mode) untuk setiap anggota."""
    user_id = get_request_user_id()
    today_str = datetime.now().strftime("%Y-%m-%d")

    conn = get_db_connection()
    room = conn.execute("""
        SELECT r.id, r.name, r.topic, r.room_type, r.access_code, r.max_members, r.created_by,
               u.username AS host_name,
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

    member_rows = conn.execute("""
        SELECT u.id, u.username, u.current_streak, rm.current_activity,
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
        ORDER BY today_minutes DESC, is_focusing_now DESC, u.username ASC
    """, (today_str, today_str, room_id)).fetchall()
    conn.close()

    members = []
    total_room_minutes = 0
    for m in member_rows:
        md = dict(m)
        md["is_focusing_now"] = bool(md["is_focusing_now"])
        total_room_minutes += md["today_minutes"] or 0
        members.append(md)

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

    # 1. Teman yang sudah accepted
    friend_rows = conn.execute("""
        SELECT u.id, u.username, u.current_streak,
               (SELECT r.name FROM room_members rm JOIN study_rooms r ON rm.room_id = r.id
                WHERE rm.user_id = u.id ORDER BY rm.joined_at DESC LIMIT 1) AS active_room,
               (SELECT rm.current_activity FROM room_members rm
                WHERE rm.user_id = u.id ORDER BY rm.joined_at DESC LIMIT 1) AS room_activity,
               EXISTS(SELECT 1 FROM focus_sessions fs WHERE fs.user_id = u.id AND fs.status = 'running') AS in_focus
        FROM friendships f
        JOIN users u ON (
            (f.requester_id = ? AND u.id = f.addressee_id)
            OR (f.addressee_id = ? AND u.id = f.requester_id)
        )
        WHERE f.status = 'accepted'
        ORDER BY u.username ASC
    """, (user_id, user_id)).fetchall()

    online_friends = []
    offline_friends = []
    for row in friend_rows:
        item = dict(row)
        if query and query not in item["username"].lower():
            continue
        is_online = bool(item["active_room"] or item["in_focus"])
        if is_online:
            status_text = (
                f"Di Room {item['active_room']}"
                if item["active_room"]
                else "Sedang Focus Timer"
            )
            online_friends.append({
                "id": item["id"],
                "username": item["username"],
                "current_streak": item["current_streak"] or 0,
                "status_text": status_text
            })
        else:
            offline_friends.append({
                "id": item["id"],
                "username": item["username"],
                "current_streak": item["current_streak"] or 0,
                "status_text": f"Streak {item['current_streak'] or 0} hari"
            })

    # 2. Permintaan pertemanan masuk (pending)
    req_rows = conn.execute("""
        SELECT f.id AS friendship_id, u.id AS user_id, u.username, u.current_streak
        FROM friendships f
        JOIN users u ON u.id = f.requester_id
        WHERE f.addressee_id = ? AND f.status = 'pending'
        ORDER BY f.created_at DESC
    """, (user_id,)).fetchall()
    incoming_requests = [
        dict(r) for r in req_rows
        if not query or query in r["username"].lower()
    ]

    # 3. Pengguna lain yang belum berteman (Discover)
    discover_rows = conn.execute("""
        SELECT u.id, u.username, u.current_streak
        FROM users u
        WHERE u.id != ?
          AND NOT EXISTS (
              SELECT 1 FROM friendships f
              WHERE ((f.requester_id = ? AND f.addressee_id = u.id)
                  OR (f.addressee_id = ? AND f.requester_id = u.id))
                AND f.status IN ('accepted', 'pending')
          )
        ORDER BY u.username ASC
        LIMIT 10
    """, (user_id, user_id, user_id)).fetchall()
    discover = [
        dict(r) for r in discover_rows
        if not query or query in r["username"].lower()
    ]

    conn.close()
    return jsonify({
        "online_friends": online_friends,
        "offline_friends": offline_friends,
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
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        print(f"\n  KawanFokus berjalan di:")
        print(f"  - Laptop : http://127.0.0.1:{port}")
        print(f"  - HP/LAN : http://{local_ip}:{port}  (pastikan HP di Wi-Fi yang sama)\n")
    app.run(host="0.0.0.0", port=port, debug=True)
