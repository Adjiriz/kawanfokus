# KawanFokus

**KawanFokus** adalah aplikasi web produktivitas belajar sosial bergaya *mobile-first* yang membantu mahasiswa membangun kebiasaan belajar mandiri secara terarah dan konsisten. Pengguna dapat mengatur mata kuliah beserta target belajarnya, menjalankan sesi *focus timer*, memantau progres dan *streak* harian, serta belajar bersama teman di ruang belajar virtual (*Virtual Study Room*) tanpa panggilan suara maupun video.

---

## Fitur Utama

- **Autentikasi Pengguna:** Alur lengkap *Splash Screen*, *Sign Up*, dan *Log In* yang tersimpan ke database SQLite (tersedia juga akun demo siap pakai).
- **Homepage & Ringkasan Harian:** Menampilkan sapaan personal, kalender konsistensi mingguan (*Your Consistency*), status sesi aktif, rencana belajar hari ini (*Plan for Today*), dan daftar teman yang sedang aktif (*Active Friends*).
- **Personal Goals & Mata Kuliah (`/target`):** Menambah, melihat, mengubah status (`todo`, `in_progress`, `done`), serta menghapus mata kuliah dan target belajar harian.
- **Focus Timer (`/timer`):** Menjalankan sesi fokus dan jeda terukur yang terhubung dengan target belajar serta tercatat ke riwayat sesi.
- **Virtual Study Room (`/room`):** Membuat atau bergabung ke *Public* maupun *Private Study Room* (menggunakan kode akses) untuk belajar bersama sambil memantau status dan progres peserta lain.
- **Progress, Streak & Challenges (`/progress`, `/challenge`):** Memantau statistik belajar, *Study Streak*, galeri *Achievement*, dan *Weekly Challenges* untuk menjaga konsistensi.
- **Social & Friends (`/social`):** Mencari teman, mengirim/menerima permintaan pertemanan, dan memantau teman yang sedang aktif belajar.

---

## Teknologi yang Digunakan

- **Backend:** Python, Flask, Flask-CORS
- **Database:** SQLite (`kawanfokus.db`, dibuat otomatis saat aplikasi pertama kali dijalankan)
- **Frontend:** HTML5 (Jinja2 Templates), Tailwind CSS (CDN), Vanilla JavaScript

---

## Struktur Proyek

```text
KawanFokus_sbf/
├── app.py                   # Server utama Flask, routing halaman & REST API
├── database.py              # Skema & inisialisasi tabel SQLite
├── requirements.txt         # Daftar dependensi Python (Flask, Flask-CORS)
├── templates/               # File HTML (Jinja2)
│   ├── base.html            # Layout utama bergaya mobile (max-w-md)
│   ├── components/          # Komponen reusable (bottom_nav, community_tabs)
│   ├── index.html           # Splash screen
│   ├── login.html           # Halaman masuk
│   ├── signup.html          # Halaman pendaftaran
│   ├── home.html            # Homepage
│   ├── target.html          # Manajemen mata kuliah & target belajar
│   ├── timer.html           # Focus Timer
│   ├── room.html            # Virtual Study Room
│   ├── challenge.html       # Weekly Challenges
│   ├── progress.html        # Statistik progres & achievement
│   └── social.html          # Pertemanan & Active Friends
└── static/
    ├── css/                 # Styling tambahan (style.css)
    └── js/                  # Logika frontend (app, target, timer, room, challenge, progress, social)
```

---

## Cara Menjalankan di Komputer Anda

### Prasyarat
- **Python 3.10+** ([python.org](https://www.python.org/downloads/))
- **Git** (opsional, jika menggunakan metode *clone*)

### 1. Ambil Kode Proyek

**Opsi A — Clone menggunakan Git (Disarankan):**
```bash
git clone https://github.com/yyyaf/KawanFokus_sbf.git
cd KawanFokus_sbf
```

**Opsi B — Download ZIP:**
Klik tombol **Code → Download ZIP** di halaman repositori GitHub, ekstrak file ZIP-nya, lalu buka terminal di dalam folder hasil ekstrak tersebut.

### 2. Buat Virtual Environment & Install Dependensi

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Jalankan Aplikasi

```bash
python app.py
```

Saat pertama kali dijalankan, `kawanfokus.db` beserta seluruh tabel dan akun demo akan dibuat secara otomatis.

### 4. Buka di Browser

Akses alamat berikut di browser Anda:
```text
http://127.0.0.1:5000
```

> **Tips:** Untuk tampilan terbaik seperti aplikasi HP di desktop, tekan `F12` lalu aktifkan mode *Device Toolbar* (`Ctrl+Shift+M`).

### Akun Demo & Uji Coba Fitur Sosial
- **Akun Demo:** `demo@kawanfokus.id` / `demo123` (atau langsung daftar akun baru melalui halaman **Sign Up**).
- **Mengetes Study Room & Pertemanan:** Buka `http://127.0.0.1:5000` di **2 browser berbeda** (atau 1 jendela normal + 1 jendela *Incognito*) lalu masuk dengan 2 akun berbeda untuk mencoba mengirim permintaan pertemanan dan bergabung ke Study Room yang sama.
