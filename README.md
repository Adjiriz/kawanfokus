# KawanFokus

Repositori ini berisi backend API untuk **KawanFokus**, platform produktivitas belajar sosial yang membantu mahasiswa membangun kebiasaan belajar mandiri secara terarah dan konsisten. Melalui aplikasi ini, mahasiswa dapat menetapkan mata kuliah beserta target belajarnya, menjalankan sesi *focus timer*, serta belajar bersama di dalam ruang belajar virtual (*public* maupun *private study room*) untuk saling memantau status sesi, materi yang dipelajari, durasi fokus, dan progres penyelesaian target secara *real-time* tanpa panggilan suara maupun video.

---

## Fitur Utama

- **Focus Timer & Personal Goals:** Mengelola daftar mata kuliah, merinci target belajar harian, mengatur durasi sesi fokus dan jeda, serta melacak persentase penyelesaian target.
- **Virtual Study Room:** Membuat atau bergabung ke *Public* dan *Private Study Room* (via kode akses) untuk belajar bersama sambil melihat progres dan status belajar anggota lain secara *real-time* tanpa kamera/suara.
- **Gamification & Achievement:** Mendorong konsistensi belajar melalui *Study Streak*, galeri *Achievement*, *Weekly Challenges*, serta *Room Challenges* kolaboratif.

---

## Struktur Proyek

```text
KawanFokus_sbf/
├── app.py             # Server utama Flask & routing REST API
├── database.py        # Skema SQLite & inisialisasi tabel (users, courses, goals, focus_sessions)
├── requirements.txt   # Daftar library Python (Flask, Flask-CORS)
└── .gitignore         # Pengecualian file lokal (venv/, *.db)