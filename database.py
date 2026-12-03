import sqlite3

DB_NAME = "kawanfokus.db"


def get_db_connection():
    """Membuka koneksi ke SQLite dan mengatur agar hasil query bisa diakses seperti dictionary."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Membuat tabel-tabel inti KawanFokus jika belum ada."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Tabel Pengguna
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            current_streak INTEGER DEFAULT 0,
            last_study_date TEXT
        )
    """)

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

    # Buat 1 akun dummy awal agar bisa langsung dipakai mengetes fitur tanpa bikin halaman login dulu
    cursor.execute("""
        INSERT OR IGNORE INTO users (id, username, email, password_hash)
        VALUES (1, 'mahasiswa_demo', 'demo@kawanfokus.id', 'demo123')
    """)

    conn.commit()
    conn.close()
    print("Database dan tabel inti KawanFokus berhasil disiapkan!")


if __name__ == "__main__":
    init_db()