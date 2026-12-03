from flask import Flask, jsonify, request
from flask_cors import CORS
from database import get_db_connection, init_db

app = Flask(__name__)
CORS(app)

# Pastikan tabel database tersedia setiap kali aplikasi dijalankan
init_db()

# Untuk tahap awal MVP sebelum halaman login aktif, gunakan akun demo (id = 1)
DEMO_USER_ID = 1


@app.route("/", methods=["GET"])
def health_check():
    """Cek apakah server backend menyala."""
    return jsonify({
        "status": "ok",
        "app": "KawanFokus API",
        "message": "Server backend berjalan lancar!"
    })


# ==========================================
# ENDPOINT MATA KULIAH (COURSES)
# ==========================================

@app.route("/api/courses", methods=["GET"])
def get_courses():
    """Mengambil semua daftar mata kuliah milik pengguna."""
    conn = get_db_connection()
    courses = conn.execute(
        "SELECT id, name FROM courses WHERE user_id = ? ORDER BY id DESC",
        (DEMO_USER_ID,)
    ).fetchall()
    conn.close()

    return jsonify([dict(row) for row in courses])


@app.route("/api/courses", methods=["POST"])
def create_course():
    """Menambahkan mata kuliah baru."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()

    if not name:
        return jsonify({"error": "Nama mata kuliah tidak boleh kosong."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO courses (user_id, name) VALUES (?, ?)",
        (DEMO_USER_ID, name)
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    return jsonify({"id": new_id, "name": name}), 201


# ==========================================
# ENDPOINT TARGET BELAJAR (PERSONAL GOALS)
# ==========================================

@app.route("/api/goals", methods=["GET"])
def get_goals():
    """Mengambil daftar target belajar beserta ringkasan progres selesai."""
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT g.id, g.title, g.status, g.course_id, c.name AS course_name
        FROM goals g
        JOIN courses c ON g.course_id = c.id
        WHERE g.user_id = ?
        ORDER BY g.id DESC
    """, (DEMO_USER_ID,)).fetchall()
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
    course_id = data.get("course_id")
    title = (data.get("title") or "").strip()

    if not course_id or not title:
        return jsonify({"error": "Nama mata kuliah dan judul target belajar tidak boleh kosong."}), 400

    conn = get_db_connection()
    course = conn.execute(
        "SELECT id FROM courses WHERE id = ? AND user_id = ?",
        (course_id, DEMO_USER_ID)
    ).fetchone()

    if not course:
        conn.close()
        return jsonify({"error": "Mata kuliah tidak ditemukan."}), 404

    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO goals (user_id, course_id, title, status) VALUES (?, ?, ?, 'todo')",
        (DEMO_USER_ID, course_id, title)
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
    new_status = data.get("status")

    if new_status not in ("todo", "in_progress", "done"):
        return jsonify({"error": "Status harus berupa 'todo', 'in_progress', atau 'done'."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE goals SET status = ? WHERE id = ? AND user_id = ?",
        (new_status, goal_id, DEMO_USER_ID)
    )
    conn.commit()
    updated = cursor.rowcount
    conn.close()

    if updated == 0:
        return jsonify({"error": "Target belajar tidak ditemukan."}), 404

    return jsonify({"id": goal_id, "status": new_status})


if __name__ == "__main__":
    app.run(debug=True, port=5000)