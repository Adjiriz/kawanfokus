from datetime import datetime, timedelta, timezone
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
    """Halaman Virtual Study Room (placeholder tahap 1)."""
    return render_template("room.html", active_tab="room")


@app.route("/progress", methods=["GET"])
def progress_page():
    """Halaman Progress & Streak (placeholder tahap 1)."""
    return render_template("progress.html", active_tab="progress")


@app.route("/social", methods=["GET"])
def social_page():
    """Halaman Social & Active Friends (placeholder tahap 1)."""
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


if __name__ == "__main__":
    app.run(debug=True, port=5000)
