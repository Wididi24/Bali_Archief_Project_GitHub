"""
wsgi.py
=======
WSGI entry point for PythonAnywhere deployment.

════════════════════════════════════════════════════════════════════════════════
PANDUAN LENGKAP HOSTING DI PYTHONANYWHERE
════════════════════════════════════════════════════════════════════════════════

PERSIAPAN (lakukan sekali)
──────────────────────────

1. DAFTAR / LOGIN
   Buka https://www.pythonanywhere.com dan buat akun gratis (atau berbayar
   jika ingin domain custom / lebih banyak resource).

2. UPLOAD PROJECT
   Ada dua cara:

   a) Via Files tab (lebih mudah untuk proyek kecil):
      - Klik tab "Files" di dashboard PythonAnywhere.
      - Navigasi ke /home/<username>/
      - Klik "Upload a file" dan upload file ZIP project.
      - Buka Bash console (tab "Consoles" → Bash), lalu:

          cd ~
          unzip Bali_Archief_Project_vXX.zip
          # Pastikan struktur folder:  ~/Bali_Archief_Project/app.py  ada

   b) Via Git (direkomendasikan untuk pengembangan berkelanjutan):
      - Buka Bash console, lalu:

          cd ~
          git clone https://github.com/<username>/bali-archief.git Bali_Archief_Project

3. INSTALL DEPENDENCIES
   Di Bash console, jalankan:

       pip3.10 install --user flask flask-login werkzeug owlready2

   owlready2 adalah dependensi wajib sejak v4 (OWLReady2 backend).
   Versi minimum yang telah diuji: owlready2==0.50.

   Jika menggunakan Google Drive (opsional):

       pip3.10 install --user google-auth google-auth-httplib2 google-api-python-client

   Catatan: gunakan pip3.10 (atau versi Python yang sama dengan web app Anda).

4. BUAT WEB APP
   a) Klik tab "Web" di dashboard PythonAnywhere.
   b) Klik "Add a new web app".
   c) Pilih domain (contoh: username.pythonanywhere.com) → Next.
   d) Pilih "Manual configuration" (BUKAN Flask) → Next.
   e) Pilih versi Python → Python 3.10 → Next.

5. KONFIGURASI SOURCE CODE & WSGI
   Di tab Web, scroll ke bagian "Code":

   a) Source code:
      Isi dengan path absolut ke folder project:
          /home/<username>/Bali_Archief_Project

   b) Working directory:
      Isi dengan path yang sama:
          /home/<username>/Bali_Archief_Project

   c) WSGI configuration file:
      Klik link file WSGI yang ada (biasanya /var/www/..._wsgi.py).
      HAPUS semua isinya, ganti dengan kode ini:

      ─────────────────────────────────────────────────────────────
      import sys, os
      project = '/home/<username>/Bali_Archief_Project'
      if project not in sys.path:
          sys.path.insert(0, project)
      from app import app as application
      ─────────────────────────────────────────────────────────────

      Ganti <username> dengan username PythonAnywhere Anda, lalu Save.

6. SET ADMIN PASSWORD (environment variable)
   Di tab Web → bagian "Environment variables" (atau di Bash console):

       # Tambah di file ~/.bashrc atau set via Web tab:
       export ADMIN_PASSWORD="password-pilihan-anda"

   Atau langsung di app.py jika tidak ada env var support di plan gratis:

       ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "ganti-ini")

7. RELOAD
   Klik tombol hijau "Reload" di bagian atas tab Web.
   Tunggu beberapa detik, lalu buka:
       https://<username>.pythonanywhere.com

════════════════════════════════════════════════════════════════════════════════
DEPLOY ULANG SETELAH ADA PERUBAHAN
════════════════════════════════════════════════════════════════════════════════

Setiap kali ada perubahan file:

    cd ~/Bali_Archief_Project
    # Upload file baru via Files tab atau git pull

    # Kemudian reload app:
    # Cara 1 — via Web tab: klik "Reload"
    # Cara 2 — via Bash console:
    touch /var/www/<username>_pythonanywhere_com_wsgi.py

════════════════════════════════════════════════════════════════════════════════
TROUBLESHOOTING UMUM
════════════════════════════════════════════════════════════════════════════════

ERROR: ModuleNotFoundError (flask, werkzeug, dll.)
  → Jalankan lagi:  pip3.10 install --user flask flask-login werkzeug owlready2
  → Pastikan versi Python di web app = versi yang digunakan pip.

ERROR: ModuleNotFoundError: No module named 'owlready2'
  → owlready2 adalah dependensi wajib sejak v4.
  → Jalankan: pip3.10 install --user owlready2
  → Verifikasi: python3.10 -c "import owlready2; print('ok')"

ERROR: 500 Internal Server Error
  → Buka tab Web → klik "Error log" → cari baris terbaru.
  → Pastikan path di wsgi.py sudah benar (ganti <username>).

ERROR: OWX file not found
  → Pastikan folder ontology/ ada di Bali_Archief_Project/
  → Cek via Bash:  ls ~/Bali_Archief_Project/ontology/

Perubahan ontologi tidak muncul setelah edit admin
  → App meng-cache ontologi saat startup. Setelah edit via admin panel,
    engine akan reload otomatis. Jika tidak, klik Reload di tab Web.

Runtime .owl file dan sinkronisasi Protégé
  → Setiap edit via admin panel menulis ke BaliColonialEraHeritage.owl
    (RDF/XML) di folder ontology/. File .owx (OWL/XML) TIDAK dimodifikasi.
  → Jika Anda mengekspor ulang dari Protégé (menghasilkan .owx baru),
    HAPUS file .owl terlebih dahulu agar engine membaca .owx yang baru:
        rm ~/Bali_Archief_Project/ontology/BaliColonialEraHeritage.owl
    Kemudian klik Reload di tab Web.

Foto tidak tersimpan
  → Pastikan folder static/images/pending/ dan static/images/heritage/ ada:
      mkdir -p ~/Bali_Archief_Project/static/images/pending
      mkdir -p ~/Bali_Archief_Project/static/images/heritage

════════════════════════════════════════════════════════════════════════════════
GOOGLE DRIVE (opsional)
════════════════════════════════════════════════════════════════════════════════

Lihat SETUP_GOOGLE.md untuk panduan integrasi foto ke Google Drive.
Jika tidak dikonfigurasi, foto tetap disimpan secara lokal — app tetap berjalan.

════════════════════════════════════════════════════════════════════════════════
AKSES ADMIN
════════════════════════════════════════════════════════════════════════════════

    https://<username>.pythonanywhere.com/admin/login

Default: admin / admin123   ← UBAH SEGERA via menu "Ganti Password" setelah login.
"""

import sys
import os

# Absolute path to project root — ganti <username> jika perlu
project_home = os.path.dirname(os.path.abspath(__file__))
if project_home not in sys.path:
    sys.path.insert(0, project_home)

from app import app as application  # noqa: F401
