# Bali Archief — KMS Peninggalan Kolonial Bali

> **Pengembangan Sistem Manajemen Pengetahuan Berbasis Ontologi untuk Dokumentasi Peninggalan Sejarah Masa Kolonial di Bali**

**Tugas Akhir · Program Studi Teknik Informatika**

---

## Struktur Proyek

```
Bali_Archief_Project/
├── app.py                      # Flask app — semua route & API endpoint
├── ontology_engine.py          # OWL parser, Wu-Palmer, Jaccard, caching individual
├── ontology_editor.py          # CRUD langsung ke file ontologi (RDF/XML) + normalisasi input OWL
├── evaluation.py               # Evaluasi NDCG@K sistem rekomendasi
├── auth.py                     # Autentikasi admin (SQLite)
├── wsgi.py                     # Entry point PythonAnywhere + panduan deployment
├── requirements.txt
│
├── ontology/
│   ├── BaliColonialEraHeritage.rdf   # OWL 2 DL (RDF/XML, Protégé export, HermiT-verified)
│   ├── eval_results.json             # Hasil evaluasi NDCG@5
│   └── heritage_data.json            # Data pendukung peninggalan
│
├── templates/
│   ├── base.html               # Layout dasar + navbar + footer
│   ├── index.html              # Beranda (list + peta split 40/60)
│   ├── rekomendasi.html        # Halaman rekomendasi semantik + filter
│   ├── peta.html               # Peta fullscreen dengan legend kategori
│   ├── detail.html             # Detail peninggalan (galeri, relasi, rekomendasi, peta)
│   ├── usulan.html             # Form usulan publik (SweetAlert2 feedback)
│   ├── admin_login.html
│   ├── admin_dashboard.html    # Dashboard usulan + shortcut kelola ontologi
│   ├── admin_detail.html       # Detail & update status usulan
│   ├── admin_ontologi.html     # Daftar semua individu ontologi
│   ├── admin_ontologi_form.html # Form tambah/edit individu OWL
│   └── admin_change_password.html
│
├── static/
│   └── images/
│       ├── logo.png
│       ├── icon.svg
│       ├── image_not_available.jpg
│       ├── maps/               # SVG ikon layanan peta (gmaps, osm, waze, …)
│       ├── heritage/           # Foto per peninggalan: heritage/{id}/
│       ├── pending/            # Foto dari usulan yang belum diverifikasi
│       └── verified/           # Foto usulan yang sudah diverifikasi
│
└── data/
    ├── admin.db                # SQLite — akun admin
    └── submissions/            # JSON per usulan: {id}.json
```

---

## Teknologi

| Layer               | Teknologi                                                           |
| ------------------- | ------------------------------------------------------------------- |
| Ontologi            | OWL 2 DL · Protégé · HermiT (offline consistency check) · owlready2 (runtime parser) |
| Backend             | Python 3.10 · Flask · Flask-Login                                   |
| Semantic Similarity | Wu-Palmer (1994) — ontology path-based                              |
| Set Similarity      | Jaccard coefficient — set-based                                     |
| Frontend            | Tailwind CSS (Play CDN) · Leaflet.js · OpenStreetMap · Lucide Icons |
| Font                | Lora (display) · Inter (body) — Google Fonts                        |
| Popup/Notifikasi    | SweetAlert2 (CDN)                                                   |
| Deployment          | PythonAnywhere (WSGI)                                               |
| Foto Cloud          | Lokal — `static/images/` (integrasi Google Drive belum disertakan)  |

---

## Instalasi Lokal

```bash
# 1. Install dependencies (lihat requirements.txt — termasuk owlready2,
#    wajib untuk parsing ontologi, bukan hanya flask/flask-login/werkzeug)
pip install -r requirements.txt

# 2. Jalankan server development
python app.py

# 3. Buka browser
http://localhost:5000

# 4. Admin panel
http://localhost:5000/admin/login
```

> **Akun admin default:** dibuat otomatis hanya saat `data/admin.db` masih
> kosong, memakai env var `ADMIN_USERNAME` / `ADMIN_PASSWORD` (default:
> `admin` / `baliarchief-admin` — lihat `auth.py`). Jika `data/admin.db`
> yang dipakai sudah pernah berisi akun sebelumnya, default ini **tidak
> berlaku**: hapus/pindahkan file tersebut lalu jalankan ulang
> `python app.py` untuk membuat akun baru, atau login memakai password
> yang sudah pernah diset. Setelah berhasil login, segera ganti password
> lewat menu **Ganti Password**.

---

## Deployment ke PythonAnywhere

Panduan lengkap ada di **`wsgi.py`** (bisa dibuka sebagai teks).  
Ringkasan langkah:

```
1. Daftar / login di https://www.pythonanywhere.com
2. Upload ZIP project → ekstrak ke ~/Bali_Archief_Project/
3. Bash console:
     pip3.10 install --user -r requirements.txt
4. Tab Web → Add new web app → Manual configuration → Python 3.10
5. Source code & Working directory → /home/<username>/Bali_Archief_Project
6. Edit WSGI file → tambahkan:
     import sys, os
     sys.path.insert(0, '/home/<username>/Bali_Archief_Project')
     from app import app as application
7. Klik Reload → buka https://<username>.pythonanywhere.com
```

Lihat `wsgi.py` untuk panduan troubleshooting, Google Drive, dan update ulang.

---

## Halaman Publik

| URL            | Halaman                                                        |
| -------------- | -------------------------------------------------------------- |
| `/`            | Beranda — daftar peninggalan + peta interaktif                 |
| `/rekomendasi` | Rekomendasi semantik — pilih objek, lihat 5 rekomendasi serupa |
| `/peta`        | Peta fullscreen seluruh peninggalan                            |
| `/detail/<id>` | Detail lengkap satu peninggalan                                |
| `/usulan`      | Form usulan penambahan peninggalan baru                        |

---

## Admin Panel

| URL                           | Fungsi                                                |
| ----------------------------- | ----------------------------------------------------- |
| `/admin/login`                | Login admin                                           |
| `/admin/dashboard`            | Manajemen usulan (CRUD) + shortcut ke kelola ontologi |
| `/admin/usulan/<id>`          | Detail + update status usulan                         |
| `/admin/ontologi`             | Daftar semua individu di ontologi OWL                 |
| `/admin/ontologi/tambah`      | Tambah individu baru ke OWL                           |
| `/admin/ontologi/<id>/edit`   | Edit individu yang ada                                |
| `/admin/ontologi/<id>/delete` | Hapus individu dari OWL                               |
| `/admin/change-password`      | Ganti password admin                                  |

> Semua perubahan ontologi melalui admin panel langsung memodifikasi file `BaliColonialEraHeritage.rdf`. Backup otomatis dibuat di `BaliColonialEraHeritage.rdf.bak` sebelum setiap penulisan (lihat fungsi `_save()` di `ontology_editor.py`). Perubahan struktural (kelas baru, properti baru) tetap harus dilakukan via Protégé.

### Normalisasi Input Admin ke OWL

Setiap input dari admin form dinormalisasi sebelum ditulis ke file ontologi (RDF/XML) agar konsisten dengan konvensi ontologi:

| Tipe Input                                      | Aturan                        | Contoh                                        |
| ----------------------------------------------- | ----------------------------- | --------------------------------------------- |
| Nama peninggalan (individual IRI)               | `Title_Case_With_Underscores` | `"gedong kirtya baru"` → `Gedong_Kirtya_Baru` |
| Nilai referensi kelas (kategori, kondisi, dll.) | `Title_Case_With_Underscores` | `"tinggal sebagian"` → `Tinggal_Sebagian`     |
| Data string (alamat, nama lain)                 | Disimpan apa adanya           | —                                             |
| Data numerik (lat, lon, elevasi, luas)          | Disimpan apa adanya           | —                                             |

Fungsi: `normalize_form_data()` di `ontology_editor.py`.

---

## API Endpoints

| Method | URL                     | Deskripsi                             |
| ------ | ----------------------- | ------------------------------------- |
| `GET`  | `/api/stats`            | Statistik agregat ontologi            |
| `GET`  | `/api/peninggalan`      | Daftar peninggalan (filterable)       |
| `GET`  | `/api/peninggalan/<id>` | Detail satu peninggalan + daftar foto |
| `GET`  | `/api/rekomendasi/<id>` | Rekomendasi semantik top-5            |
| `GET`  | `/api/relasi/<id>`      | Relasi bagianDari (parent & children) |
| `GET`  | `/api/evaluasi?k=5`     | Evaluasi NDCG@K sistem rekomendasi    |
| `GET`  | `/api/form-options`     | Opsi dropdown untuk form usulan       |
| `POST` | `/api/usulan`           | Submit usulan peninggalan baru        |

### Filter `GET /api/peninggalan`

| Parameter   | Contoh nilai                               |
| ----------- | ------------------------------------------ |
| `kategori`  | `Bangunan`, `Situs`, `Struktur`            |
| `periode`   | `Kolonial_Belanda`, `Pendudukan_Jepang`    |
| `kondisi`   | `Utuh`, `Tinggal_Sebagian`, `Musnah`       |
| `kabupaten` | `Buleleng`, `Denpasar`, … (partial match)  |
| `q`         | pencarian teks bebas pada nama peninggalan |

---

## Metode Similaritas

### Wu-Palmer Similarity — Semantik Ontologi

Digunakan untuk properti berbasis kelas dalam hierarki ontologi: **Kategori**, **Fungsi Lampau**, **Periode Kolonial**, **Kondisi**.

```
sim_WP(c1, c2) = 2 × depth(LCA(c1, c2)) / (depth(c1) + depth(c2))
```

LCA = _Least Common Ancestor_ dalam pohon kelas OWL. Skor 1.0 jika kelas identik, mendekati 0.0 jika sangat jauh dalam hierarki.

**Referensi:** Wu, Z., & Palmer, M. (1994). Verbs semantics and lexical selection. _Proceedings of ACL_, 133–138.

### Jaccard Similarity — Berbasis Himpunan

Digunakan untuk properti multi-nilai non-hierarkis: **Bahan**, **Lokasi**.

```
J(A, B) = |A ∩ B| / |A ∪ B|
```

### Bobot Kombinasi (6 Dimensi)

| Dimensi       | Metode    | Bobot |
| ------------- | --------- | ----- |
| Kategori      | Wu-Palmer | 25%   |
| Fungsi Lampau | Wu-Palmer | 25%   |
| Periode       | Wu-Palmer | 20%   |
| Bahan         | Jaccard   | 15%   |
| Kondisi       | Wu-Palmer | 10%   |
| Lokasi        | Jaccard   | 5%    |

> **Catatan penting:** Ini adalah sistem KMS berbasis ontologi, **bukan** aplikasi Semantic Web. Tidak digunakan SPARQL endpoint maupun triple store. Ontologi berperan sebagai struktur pengetahuan untuk komputasi similaritas semantik deterministik — tidak memerlukan pelatihan model ML.

---

## Evaluasi Sistem

Evaluasi menggunakan **NDCG@K** (_Normalized Discounted Cumulative Gain_) dengan ground truth 6-dimensi berbasis label dari ontologi.

**Skema relevansi (graded):**

| Kondisi                                        | Skor              |
| ---------------------------------------------- | ----------------- |
| Kategori berbeda (gate wajib)                  | 0 — tidak relevan |
| Periode berbeda jika keduanya ada (gate wajib) | 0 — tidak relevan |
| Fungsi Lampau identik                          | +2                |
| Bahan ada irisan (Jaccard > 0)                 | +1                |
| Kondisi identik                                | +1                |
| Lokasi ada irisan                              | +1                |

**Hasil evaluasi (K=5, n=95 query):**

| Metrik      | Nilai      |
| ----------- | ---------- |
| Mean NDCG@5 | **95.77%** |
| Min NDCG@5  | 43.94%     |
| Max NDCG@5  | 100%       |

---

## Data Ontologi

| Statistik                           | Nilai  |
| ----------------------------------- | ------ |
| Total PeninggalanMasaKolonial       | **96** |
| Kolonial Belanda                    | 75     |
| Pendudukan Jepang                   | 21     |
| Total Classes                       | 33     |
| Object Properties                   | 14     |
| Data Properties                     | 12     |
| Total Individuals (semua kelas)     | 220    |
| Kabupaten/Kota tercakup             | 8      |
| Objek dengan fungsi lampau tercatat | 80     |
| Objek dengan koordinat              | 42     |

### Kelas Utama Ontologi

```
owl:Thing
├── PeninggalanMasaKolonial
├── KategoriPeninggalan
│   ├── Bangunan
│   ├── Situs
│   └── Struktur
├── PeriodeKolonial
│   ├── Kolonial_Belanda
│   └── Pendudukan_Jepang
├── FungsiLampau
├── FungsiKini
├── KondisiPeninggalan
├── BahanPembuatan
├── LokasiPeninggalan
│   └── Kabupaten / Kecamatan / Desa
└── Pihak
    ├── Pemerintah / BUMN / BUMD / TNI / Swasta / …
```

### Object Properties Utama

| Property                                         | Domain → Range                                    |
| ------------------------------------------------ | ------------------------------------------------- |
| `merupakanKategori`                              | PeninggalanMasaKolonial → KategoriPeninggalan     |
| `terkaitPeriodeKolonial`                         | PeninggalanMasaKolonial → PeriodeKolonial         |
| `memilikiFungsiLampau`                           | PeninggalanMasaKolonial → FungsiLampau            |
| `memilikiFungsiKini`                             | PeninggalanMasaKolonial → FungsiKini              |
| `memilikiKondisi`                                | PeninggalanMasaKolonial → KondisiPeninggalan      |
| `menggunakanBahan`                               | PeninggalanMasaKolonial → BahanPembuatan          |
| `berlokasiDi`                                    | PeninggalanMasaKolonial → LokasiPeninggalan       |
| `merupakanBagianDari`                            | PeninggalanMasaKolonial → PeninggalanMasaKolonial |
| `dibangunOleh` / `dimilikiOleh` / `dikelolaOleh` | → Pihak                                           |

### Data Properties

| Property                                               | Tipe                |
| ------------------------------------------------------ | ------------------- |
| `koordinatLintang` / `koordinatBujur`                  | xsd:decimal         |
| `memilikiAlamat`                                       | xsd:string          |
| `memilikiElevasi`                                      | xsd:decimal (meter) |
| `memilikiLuas`                                         | xsd:decimal (m²)    |
| `memilikiPanjang` / `memilikiLebar` / `memilikiTinggi` | xsd:decimal (meter) |
| `memilikiNamaLain`                                     | xsd:string          |
| `tahunPembangunan`                                     | xsd:integer         |

---

## Framework Metodologi

Pengembangan ontologi mengikuti **METHONTOLOGY** (Gómez-Pérez et al., 2004):

1. Spesifikasi (ORSD + 16 Competency Questions)
2. Konseptualisasi (Concept Dictionary, pohon kelas)
3. Implementasi (Protégé, OWL 2 DL)
4. Evaluasi (HermiT consistency check + CQ evaluation + NDCG@K)

---

_Sumber data: Balai Pelestarian Kebudayaan Bali · Kolonial Belanda & Pendudukan Jepang_
