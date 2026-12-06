import os
import secrets
import sqlite3
import string

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, "kawanfokus.db")


def generate_friend_code(conn, length=4):
    """Membuat kode unik 4 karakter (huruf kapital & angka tanpa karakter ambigu)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(50):
        code = "".join(secrets.choice(alphabet) for _ in range(length))
        exists = conn.execute(
            "SELECT 1 FROM users WHERE friend_code = ?",
            (code,)
        ).fetchone()
        if not exists:
            return code
    return "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(length))


def get_db_connection():
    """Membuka koneksi ke SQLite dengan WAL mode dan busy_timeout agar aman diakses multi-thread."""
    conn = sqlite3.connect(DB_NAME, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_db():
    """Membuat tabel-tabel inti KawanFokus jika belum ada."""
    conn = get_db_connection()
    conn.execute("PRAGMA journal_mode = WAL;")
    cursor = conn.cursor()

    # 1. Tabel Pengguna
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            current_streak INTEGER DEFAULT 0,
            last_study_date TEXT,
            is_verified INTEGER DEFAULT 1,
            otp_code TEXT,
            otp_expires_at TEXT
        )
    """)

    # Migrasi aman untuk database lama agar kolom verifikasi OTP, foto profil, & kode unik tersedia
    existing_user_cols = {
        row["name"] for row in cursor.execute("PRAGMA table_info(users)").fetchall()
    }
    if "is_verified" not in existing_user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN is_verified INTEGER DEFAULT 1")
    if "otp_code" not in existing_user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN otp_code TEXT")
    if "otp_expires_at" not in existing_user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN otp_expires_at TEXT")
    if "avatar_url" not in existing_user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN avatar_url TEXT")
    if "friend_code" not in existing_user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN friend_code TEXT")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_friend_code ON users(friend_code)")

    # 2. Tabel Mata Kuliah
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)

    # 3. Tabel Target Belajar (Personal Goals)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            course_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            status TEXT DEFAULT 'todo' CHECK (status IN ('todo', 'in_progress', 'done')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (course_id) REFERENCES courses (id) ON DELETE CASCADE
        )
    """)

    # 4. Tabel Sesi Focus Timer
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS focus_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            goal_id INTEGER,
            duration_minutes INTEGER NOT NULL,
            status TEXT DEFAULT 'running' CHECK (status IN ('running', 'completed', 'aborted')),
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            end_time TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (goal_id) REFERENCES goals (id) ON DELETE SET NULL
        )
    """)

    # 5. Tabel Virtual Study Rooms
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS study_rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            topic TEXT NOT NULL,
            room_type TEXT DEFAULT 'public' CHECK (room_type IN ('public', 'private')),
            access_code TEXT UNIQUE,
            max_members INTEGER DEFAULT 10,
            created_by INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE CASCADE
        )
    """)

    # 6. Tabel Anggota Study Room
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS room_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            current_activity TEXT DEFAULT 'Sedang fokus belajar',
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(room_id, user_id),
            FOREIGN KEY (room_id) REFERENCES study_rooms (id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)

    # 7. Tabel Weekly Challenges
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            metric TEXT NOT NULL CHECK (metric IN ('sessions', 'minutes', 'goals')),
            target_value INTEGER NOT NULL,
            reward_label TEXT DEFAULT 'Badge Mingguan'
        )
    """)

    # 8. Tabel Partisipasi Challenge Pengguna
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            challenge_id INTEGER NOT NULL,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, challenge_id),
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (challenge_id) REFERENCES challenges (id) ON DELETE CASCADE
        )
    """)

    # 9. Tabel Pertemanan (Social & Friend Requests)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS friendships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            requester_id INTEGER NOT NULL,
            addressee_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(requester_id, addressee_id),
            FOREIGN KEY (requester_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (addressee_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)

    # 10. Tabel Pengaturan Timer per Akun (Pomodoro, Custom Timer, Stopwatch)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_timer_settings (
            user_id INTEGER PRIMARY KEY,
            preferred_mode TEXT DEFAULT 'pomodoro' CHECK (preferred_mode IN ('pomodoro', 'custom', 'stopwatch')),
            pomo_focus INTEGER DEFAULT 25,
            pomo_short INTEGER DEFAULT 5,
            pomo_long INTEGER DEFAULT 15,
            pomo_cycles INTEGER DEFAULT 4,
            custom_minutes INTEGER DEFAULT 45,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)

    # 11. Tabel Cache AI Study Summary per Akun (hemat RAM/CPU untuk banyak user)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ai_summaries (
            user_id INTEGER PRIMARY KEY,
            summary_text TEXT NOT NULL,
            source TEXT DEFAULT 'ollama',
            model_name TEXT DEFAULT 'qwen2.5:0.5b',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    """)

    # Buat 1 akun dummy awal agar bisa langsung dipakai mengetes fitur tanpa bikin halaman login dulu
    cursor.execute("""
        INSERT OR IGNORE INTO users (id, username, email, password_hash)
        VALUES (1, 'mahasiswa_demo', 'demo@kawanfokus.id', 'demo123')
    """)

    # Seed beberapa teman kampus demo agar halaman Social & Study Room langsung hidup
    cursor.execute("""
        INSERT OR IGNORE INTO users (id, username, email, password_hash, current_streak)
        VALUES
            (2, 'nadia_cs', 'nadia@kawanfokus.id', 'demo123', 4),
            (3, 'bima_mtk', 'bima@kawanfokus.id', 'demo123', 2),
            (4, 'rara_si', 'rara@kawanfokus.id', 'demo123', 5),
            (5, 'farhan_ti', 'farhan@kawanfokus.id', 'demo123', 1)
    """)

    # Seed Study Room awal sesuai desain Figma
    cursor.execute("""
        INSERT OR IGNORE INTO study_rooms (id, name, topic, room_type, max_members, created_by)
        VALUES
            (1, 'Kalkulus', 'Belajar Integral & Turunan Bab 4', 'public', 10, 1),
            (2, 'MD', 'Latihan Logika, Himpunan & Graph', 'public', 10, 1),
            (3, 'DDP', 'Review Dasar Pemrograman Python', 'public', 8, 1)
    """)

    # Seed Weekly Challenges awal
    cursor.execute("""
        INSERT OR IGNORE INTO challenges (id, title, description, metric, target_value, reward_label)
        VALUES
            (1, 'Sprint 5 Sesi Fokus', 'Selesaikan 5 sesi Focus Timer minggu ini', 'sessions', 5, '+50 XP'),
            (2, 'Target 120 Menit Belajar', 'Kumpulkan total 120 menit durasi fokus minggu ini', 'minutes', 120, '+100 XP'),
            (3, 'Selesaikan 3 Target Kuliah', 'Tandai 3 target belajar sebagai Done', 'goals', 3, '+75 XP')
    """)

    # Seed relasi pertemanan & kehadiran room untuk demo
    cursor.execute("""
        INSERT OR IGNORE INTO friendships (id, requester_id, addressee_id, status)
        VALUES
            (1, 1, 2, 'accepted'),
            (2, 1, 3, 'accepted'),
            (3, 4, 1, 'pending')
    """)
    cursor.execute("""
        INSERT OR IGNORE INTO room_members (room_id, user_id, current_activity)
        VALUES (1, 2, 'Belajar Integral Bab 4')
    """)

    # Pastikan semua user yang sudah ada memiliki kode unik 4 karakter
    users_without_code = cursor.execute(
        "SELECT id FROM users WHERE friend_code IS NULL OR friend_code = ''"
    ).fetchall()
    for u in users_without_code:
        code = generate_friend_code(conn)
        cursor.execute("UPDATE users SET friend_code = ? WHERE id = ?", (code, u["id"]))

    conn.commit()
    conn.close()
    print("Database dan tabel inti KawanFokus berhasil disiapkan!")


if __name__ == "__main__":
    init_db()