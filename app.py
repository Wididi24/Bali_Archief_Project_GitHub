"""
app.py
======
Flask application — Bali Archief KMS Peninggalan Kolonial Bali.

PythonAnywhere:
  - Absolute paths derived from __file__
  - WSGI: wsgi.py
  - Usulan images : static/images/pending/
  - Heritage images: static/images/heritage/{id}/
  - Submissions   : data/submissions/{id}.json
  - Admin DB      : data/admin.db
"""

import os, json, uuid, logging
from datetime import datetime

from flask import (Flask, jsonify, render_template, request,
                   redirect, url_for, flash, abort, send_from_directory)
from flask_login import (LoginManager, UserMixin, login_user,
                         logout_user, login_required, current_user)
from werkzeug.utils import secure_filename

from ontology_engine  import OntologyEngine
from evaluation       import evaluate
from auth             import init_db, get_admin, verify_password, change_password
from ontology_editor  import (add_individual, update_individual,
                               delete_individual, individual_exists,
                               normalize_form_data)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── PATHS ─────────────────────────────────────────────────────
BASE_DIR         = os.path.dirname(os.path.abspath(__file__))
OWL_PATH         = os.path.join(BASE_DIR, "ontology", "BaliColonialEraHeritage.rdf")
SUBMISSIONS_DIR  = os.path.join(BASE_DIR, "data", "submissions")
IMAGES_PENDING   = os.path.join(BASE_DIR, "static", "images", "pending")
IMAGES_VERIFIED  = os.path.join(BASE_DIR, "static", "images", "verified")
IMAGES_HERITAGE  = os.path.join(BASE_DIR, "static", "images", "heritage")

for d in [SUBMISSIONS_DIR, IMAGES_PENDING, IMAGES_VERIFIED, IMAGES_HERITAGE]:
    os.makedirs(d, exist_ok=True)

# ── FLASK ──────────────────────────────────────────────────────
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
app.config["SECRET_KEY"]         = os.environ.get("SECRET_KEY", "kms-bali-secret-key")

# ── LOGIN ──────────────────────────────────────────────────────
login_manager = LoginManager(app)
login_manager.login_view             = "admin_login"
login_manager.login_message          = "Silakan login terlebih dahulu."
login_manager.login_message_category = "warning"

class AdminUser(UserMixin):
    def __init__(self, d): self.id = str(d["id"]); self.username = d["username"]

@login_manager.user_loader
def load_user(user_id):
    from auth import _conn
    with _conn() as c:
        row = c.execute(
            "SELECT id,username,password FROM admin_user WHERE id=?", (int(user_id),)
        ).fetchone()
    return AdminUser({"id":row[0],"username":row[1],"password":row[2]}) if row else None

# ── ENGINE (global, reloadable) ────────────────────────────────
logger.info("Loading ontology engine…")
engine = OntologyEngine(OWL_PATH)
logger.info(f"Loaded: {len(engine.heritage_individuals)} individuals")

def reload_engine():
    """Re-parse the OWL after any edit and update the global engine."""
    global engine
    engine = OntologyEngine(OWL_PATH)
    logger.info(f"Engine reloaded: {len(engine.heritage_individuals)} individuals")

# ── INIT ───────────────────────────────────────────────────────
init_db()

ALLOWED_EXT = {"jpg","jpeg","png"}
def allowed_file(fn): return "." in fn and fn.rsplit(".",1)[1].lower() in ALLOWED_EXT


# ═════════════════════════════════════════════════════════════
# PUBLIC PAGES
# ═════════════════════════════════════════════════════════════
@app.route("/")
def index(): return render_template("index.html")

@app.route("/rekomendasi")
def rekomendasi(): return render_template("rekomendasi.html")

@app.route("/peta")
def peta(): return render_template("peta.html")

@app.route("/usulan")
def usulan(): return render_template("usulan.html")

@app.route("/detail/<path:heritage_id>")
def detail(heritage_id):
    if heritage_id not in engine.heritage_individuals: abort(404)
    return render_template("detail.html", heritage_id=heritage_id)


# ═════════════════════════════════════════════════════════════
# PUBLIC API
# ═════════════════════════════════════════════════════════════
@app.route("/api/stats")
def api_stats(): return jsonify(engine.get_stats())

def _thumbnail(ind_id: str) -> str:
    """Return URL of first heritage image, or placeholder."""
    img_dir = os.path.join(IMAGES_HERITAGE, ind_id)
    if os.path.isdir(img_dir):
        imgs = sorted([f for f in os.listdir(img_dir)
                       if f.rsplit(".",1)[-1].lower() in ALLOWED_EXT])
        if imgs:
            return f"/static/images/heritage/{ind_id}/{imgs[0]}"
    return "/static/images/image_not_available.jpg"

@app.route("/api/peninggalan")
def api_peninggalan():
    filters = {}
    if request.args.get("q"):        filters["q"]        = request.args.get("q")
    if request.args.get("kategori"): filters["kategori"] = request.args.get("kategori")
    if request.args.get("periode"):  filters["periode"]  = request.args.get("periode")
    if request.args.get("kondisi"):  filters["kondisi"]  = request.args.get("kondisi")
    if request.args.get("kabupaten"):filters["kabupaten"]= request.args.get("kabupaten")
    results = engine.get_peninggalan(filters or None)
    for rec in results:
        rec["thumbnail"] = _thumbnail(rec["id"])
    return jsonify(results)

@app.route("/api/peninggalan/<path:heritage_id>")
def api_peninggalan_detail(heritage_id):
    rec = engine.get_peninggalan_by_id(heritage_id)
    if not rec: abort(404)
    img_dir = os.path.join(IMAGES_HERITAGE, heritage_id)
    imgs = []
    if os.path.isdir(img_dir):
        imgs = sorted([f for f in os.listdir(img_dir)
                       if f.rsplit(".",1)[-1].lower() in ALLOWED_EXT])
    rec = dict(rec)
    sources = _get_sources(heritage_id)
    rec["heritage_images"] = [f"/static/images/heritage/{heritage_id}/{f}" for f in imgs]
    rec["image_sources"] = {f"/static/images/heritage/{heritage_id}/{f}": sources.get(f, "") for f in imgs}
    return jsonify(rec)

@app.route("/api/rekomendasi/<path:heritage_id>")
def api_rekomendasi(heritage_id):
    return jsonify({"id": heritage_id,
                    "recommendations": (engine.get_rekomendasi(heritage_id, top_n=5) or {}).get("recommendations", [])})

@app.route("/api/relasi/<path:heritage_id>")
def api_relasi(heritage_id):
    return jsonify(engine.get_relasi(heritage_id))

@app.route("/api/evaluasi")
def api_evaluasi():
    k = max(1, min(int(request.args.get("k", 5)), 20))
    return jsonify(evaluate(engine, k=k))

@app.route("/api/form-options")
def api_form_options():
    return jsonify({
        "kabupaten": engine.get_kabupaten_list(),
        "kategori":  ["Bangunan","Situs","Struktur"],
        "periode":   ["Pendudukan_Belanda","Pendudukan_Jepang"],
        "kondisi":   ["Utuh","Tinggal_Sebagian","Musnah"],
        "bahan":     ["Bata","Batu","Gamping","Logam","Padas","Paras_Bata"],
        "fungsi":    ["Gerbang","Hunian","Irigasi","Kantor","Komersial","Manufaktur",
                      "Militer","Pemandian","Sekolah_Dasar","Sekolah_Menengah_Pertama",
                      "Sumber_Air","Tempat_Bersantai",
                      "Tempat_Ibadah_Agama_Hindu","Tempat_Ibadah_Agama_Islam",
                      "Tempat_Ibadah_Agama_Katholik","Tempat_Ibadah_Agama_Protestan",
                      "Tempat_Ibadah_Agama_Tridharma",
                      "Tempat_Koleksi","Transmisi_Listrik","Transportasi"],
        "fungsiKini": ["Gerbang","Hunian","Irigasi","Kantor","Komersial","Manufaktur",
                       "Militer","Pemandian","Sekolah_Dasar","Sekolah_Menengah_Pertama",
                       "Sumber_Air","Tempat_Bersantai",
                       "Tempat_Ibadah_Agama_Hindu","Tempat_Ibadah_Agama_Islam",
                       "Tempat_Ibadah_Agama_Katholik","Tempat_Ibadah_Agama_Protestan",
                       "Tempat_Ibadah_Agama_Tridharma","Tempat_Koleksi",
                       "Transmisi_Listrik","Transportasi","Tidak_Diketahui"],
        "status":    ["Terpelihara","Tidak_Terpelihara"],
    })


# ═════════════════════════════════════════════════════════════
# PUBLIC — USULAN (renamed from laporan)
# ═════════════════════════════════════════════════════════════
@app.route("/api/usulan", methods=["POST"])
def api_usulan():
    """Receive a public heritage usulan (report)."""
    try:
        nama = request.form.get("nama","").strip()
        if not nama:
            return jsonify({"error": "Nama peninggalan wajib diisi."}), 400

        sub_id = uuid.uuid4().hex[:12]
        fotos  = []

        for f in request.files.getlist("foto"):
            if len(fotos) >= 5: break
            if not (f and f.filename and allowed_file(f.filename)): continue
            ext        = f.filename.rsplit(".",1)[1].lower()
            fname      = secure_filename(f"sub_{sub_id}_{len(fotos)+1}.{ext}")
            local_path = os.path.join(IMAGES_PENDING, fname)
            with open(local_path, "wb") as lf: lf.write(f.read())
            fotos.append(fname)

        submission = {
            "id": sub_id, "timestamp": datetime.utcnow().isoformat(),
            "status": "pending", "admin_note": "",
            "nama":           nama,
            "kategori":       request.form.get("kategori",""),
            "periode":        request.form.get("periode",""),
            "fungsi":         request.form.get("fungsi",""),
            "kabupaten":      request.form.get("kabupaten",""),
            "alamat":         request.form.get("alamat",""),
            "lat":            request.form.get("lat",""),
            "lon":            request.form.get("lon",""),
            "kondisi":        request.form.get("kondisi",""),
            "bahan":          request.form.getlist("bahan"),
            "keterangan":     request.form.get("keterangan",""),
            "pelapor_nama":   request.form.get("pelapor_nama",""),
            "pelapor_kontak": request.form.get("pelapor_kontak",""),
            "foto": fotos,
            "foto_sources": {f: "Kontribusi Pengguna" for f in fotos},
        }
        path = os.path.join(SUBMISSIONS_DIR, f"{sub_id}.json")
        with open(path,"w",encoding="utf-8") as fh:
            json.dump(submission, fh, ensure_ascii=False, indent=2)

        logger.info(f"New usulan: {sub_id} — {nama}")
        return jsonify({"success": True, "id": sub_id,
                        "message": "Usulan berhasil dikirim. Terima kasih!"})
    except Exception as e:
        logger.error(f"/api/usulan: {e}")
        return jsonify({"error": "Terjadi kesalahan server."}), 500


# ═════════════════════════════════════════════════════════════
# ADMIN — AUTH
# ═════════════════════════════════════════════════════════════
@app.route("/admin/login", methods=["GET","POST"])
def admin_login():
    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard"))
    if request.method == "POST":
        u = request.form.get("username","").strip()
        p = request.form.get("password","")
        if verify_password(u, p):
            login_user(AdminUser(get_admin(u)), remember=False)
            return redirect(request.args.get("next") or url_for("admin_dashboard"))
        flash("Username atau password salah.", "error")
    return render_template("admin_login.html")

@app.route("/admin/logout")
@login_required
def admin_logout():
    logout_user()
    flash("Anda telah keluar.", "info")
    return redirect(url_for("admin_login"))


# ═════════════════════════════════════════════════════════════
# ADMIN — USULAN DASHBOARD (CRUD)
# ═════════════════════════════════════════════════════════════
def _load_submissions(status_filter=None):
    subs = []
    if not os.path.exists(SUBMISSIONS_DIR): return subs
    for fname in sorted(os.listdir(SUBMISSIONS_DIR), reverse=True):
        if not fname.endswith(".json"): continue
        try:
            with open(os.path.join(SUBMISSIONS_DIR, fname), encoding="utf-8") as f:
                data = json.load(f)
            if status_filter and data.get("status") != status_filter: continue
            subs.append(data)
        except Exception: pass
    return subs

def _save_submission(sub):
    with open(os.path.join(SUBMISSIONS_DIR,f"{sub['id']}.json"),"w",encoding="utf-8") as f:
        json.dump(sub, f, ensure_ascii=False, indent=2)

@app.route("/admin")
@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    sf   = request.args.get("status","")
    subs = _load_submissions(sf or None)
    all_ = _load_submissions()
    counts = {
        "total":    len(all_),
        "pending":  sum(1 for s in all_ if s.get("status")=="pending"),
        "verified": sum(1 for s in all_ if s.get("status")=="verified"),
        "rejected": sum(1 for s in all_ if s.get("status")=="rejected"),
    }
    return render_template("admin_dashboard.html",
                           submissions=subs, counts=counts, status_filter=sf)

@app.route("/admin/usulan/<sub_id>")
@login_required
def admin_usulan_detail(sub_id):
    path = os.path.join(SUBMISSIONS_DIR, f"{sub_id}.json")
    if not os.path.exists(path): abort(404)
    with open(path, encoding="utf-8") as f: sub = json.load(f)
    return render_template("admin_detail.html", sub=sub)

@app.route("/admin/usulan/<sub_id>/update", methods=["POST"])
@login_required
def admin_update(sub_id):
    path = os.path.join(SUBMISSIONS_DIR, f"{sub_id}.json")
    if not os.path.exists(path): abort(404)
    with open(path, encoding="utf-8") as f: sub = json.load(f)
    ns = request.form.get("status","")
    if ns in ("pending","verified","rejected"): sub["status"] = ns
    sub["admin_note"]    = request.form.get("admin_note","").strip()
    sub["admin_updated"] = datetime.utcnow().isoformat()
    sub["admin_by"]      = current_user.username
    _save_submission(sub)
    flash(f"Usulan \"{sub['nama']}\" berhasil diperbarui.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/usulan/<sub_id>/delete", methods=["POST"])
@login_required
def admin_delete(sub_id):
    path = os.path.join(SUBMISSIONS_DIR, f"{sub_id}.json")
    if not os.path.exists(path): abort(404)
    with open(path, encoding="utf-8") as f: sub = json.load(f)
    for fname in sub.get("foto", []):
        for folder in [IMAGES_PENDING, IMAGES_VERIFIED]:
            fp = os.path.join(folder, fname)
            if os.path.exists(fp): os.remove(fp)
    os.remove(path)
    flash(f"Usulan \"{sub['nama']}\" berhasil dihapus.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/change-password", methods=["GET","POST"])
@login_required
def admin_change_password():
    if request.method == "POST":
        cur = request.form.get("current_password","")
        new = request.form.get("new_password","")
        con = request.form.get("confirm_password","")
        if not verify_password(current_user.username, cur):
            flash("Password saat ini salah.", "error")
        elif len(new) < 8:
            flash("Password baru minimal 8 karakter.", "error")
        elif new != con:
            flash("Konfirmasi password tidak cocok.", "error")
        else:
            change_password(current_user.username, new)
            flash("Password berhasil diubah.", "success")
            return redirect(url_for("admin_dashboard"))
    return render_template("admin_change_password.html")


# ═════════════════════════════════════════════════════════════
# ADMIN — ONTOLOGI CRUD
# ═════════════════════════════════════════════════════════════
# ── Options sourced directly from OWX class members ──────────────────
# FungsiPeninggalan hierarchy (used for both Lampau & Kini):
#   Administrasi: Kantor, Pengadilan, Pusat_Pemerintahan
#   Budaya: Tempat_Koleksi
#   Infrastruktur: Gerbang, Irigasi, Pemandian, Sumber_Air, Transmisi_Listrik, Transportasi
#   Komersial: Akomodasi, Manufaktur, Perdagangan, Tempat_Pertemuan
#   Pendidikan: Sekolah_Dasar, Sekolah_Menengah_Pertama
#   Pertahanan: Bunker, Peralatan_Militer
#   Rekreasi: Tempat_Bersantai
#   Residensial: Hunian, Rumah_Dinas
#   TempatIbadah > Abrahamik: Tempat_Ibadah_Agama_Islam/Katholik/Protestan
#              > Dharmik: Tempat_Ibadah_Agama_Hindu
#              > Tionghoa: Tempat_Ibadah_Agama_Tridharma
# Pihak:
#   Direct: BUMD, BUMN, Masyarakat, Pemerintah_Pusat, Perorangan, Swasta, TNI
#   Individu: Adrien-Jean_Le_Mayeur, Bernardus_Blanken, Bruder_Ignatius,
#             I_Gusti_Bagus_Jelantik, Lie_Eng_Tjie, Sunan_Prapen, W_F_J_Kroon
#   PemerintahKabupaten: Pemerintah_Kabupaten_Buleleng/Gianyar/Tabanan
#   PemerintahKolonial: Pemerintah_Kolonial_Belanda, Pemerintah_Pendudukan_Jepang
#   PemerintahKota: Pemerintah_Kota_Denpasar
#   PemerintahProvinsi: Pemerintah_Provinsi_Bali
ONTOLOGY_OPTIONS = {
    "kategori": ["Bangunan","Kawasan","Situs","Struktur"],
    "periode":  ["Kolonial_Belanda","Pendudukan_Jepang"],
    "fungsi":   [
        # Administrasi
        "Kantor","Pengadilan","Pusat_Pemerintahan",
        # Budaya
        "Tempat_Koleksi",
        # Infrastruktur
        "Gerbang","Irigasi","Pemandian","Sumber_Air","Transmisi_Listrik","Transportasi",
        # Komersial
        "Akomodasi","Manufaktur","Perdagangan","Tempat_Pertemuan",
        # Pendidikan
        "Sekolah_Dasar","Sekolah_Menengah_Pertama",
        # Pertahanan
        "Bunker","Peralatan_Militer",
        # Rekreasi
        "Tempat_Bersantai",
        # Residensial
        "Hunian","Rumah_Dinas",
        # Tempat Ibadah
        "Tempat_Ibadah_Agama_Hindu","Tempat_Ibadah_Agama_Islam",
        "Tempat_Ibadah_Agama_Katholik","Tempat_Ibadah_Agama_Protestan",
        "Tempat_Ibadah_Agama_Tridharma",
    ],
    # FungsiKini: same vocab, but no Tidak_Diketahui (not in ontology)
    "fungsiKini": [
        "Kantor","Pengadilan","Pusat_Pemerintahan",
        "Tempat_Koleksi",
        "Gerbang","Irigasi","Pemandian","Sumber_Air","Transmisi_Listrik","Transportasi",
        "Akomodasi","Manufaktur","Perdagangan","Tempat_Pertemuan",
        "Sekolah_Dasar","Sekolah_Menengah_Pertama",
        "Bunker","Peralatan_Militer",
        "Tempat_Bersantai",
        "Hunian","Rumah_Dinas",
        "Tempat_Ibadah_Agama_Hindu","Tempat_Ibadah_Agama_Islam",
        "Tempat_Ibadah_Agama_Katholik","Tempat_Ibadah_Agama_Protestan",
        "Tempat_Ibadah_Agama_Tridharma",
    ],
    "kondisi":  ["Musnah","Tinggal_Sebagian","Utuh"],
    "bahan":    ["Bata","Batu","Gamping","Karton","Kayu","Keramik","Logam","Padas","Paras_Bata"],
    "status":   ["Terpelihara","Tidak_Terpelihara"],
    # All Pihak individuals (direct + subclasses), grouped logically
    "pihak":    [
        # Direct Pihak
        "BUMD","BUMN","Masyarakat","Pemerintah_Pusat","Perorangan","Swasta","TNI",
        # PemerintahKolonial
        "Pemerintah_Kolonial_Belanda","Pemerintah_Pendudukan_Jepang",
        # PemerintahProvinsi
        "Pemerintah_Provinsi_Bali",
        # PemerintahKabupaten
        "Pemerintah_Kabupaten_Buleleng","Pemerintah_Kabupaten_Gianyar","Pemerintah_Kabupaten_Tabanan",
        # PemerintahKota
        "Pemerintah_Kota_Denpasar",
        # Individu
        "Adrien-Jean_Le_Mayeur","Bernardus_Blanken","Bruder_Ignatius",
        "I_Gusti_Bagus_Jelantik","Lie_Eng_Tjie","Sunan_Prapen","W_F_J_Kroon",
    ],
}

@app.route("/admin/ontologi")
@login_required
def admin_ontologi():
    """List all heritage individuals in the ontology."""
    items = sorted(engine.heritage_individuals.values(), key=lambda x: x["nama"])
    return render_template("admin_ontologi.html", items=items,
                           total=len(items))

@app.route("/admin/ontologi/tambah", methods=["GET","POST"])
@login_required
def admin_ontologi_tambah():
    """Add a new individual to the OWL ontology."""
    if request.method == "POST":
        try:
            data = normalize_form_data(_form_to_data(request))
            ind_id = add_individual(OWL_PATH, data)
            # Handle image uploads
            foto_files = request.files.getlist("foto")
            source_map = {i: request.form.get(f"foto_source_{i}", "").strip()
                          for i in range(len(foto_files))}
            _save_heritage_images(ind_id, foto_files, source_map)
            reload_engine()
            flash(f"Peninggalan \"{data['nama']}\" berhasil ditambahkan ke ontologi.", "success")
            return redirect(url_for("admin_ontologi"))
        except ValueError as e:
            flash(str(e), "error")
        except Exception as e:
            logger.error(f"ontologi_tambah: {e}")
            flash(f"Gagal menambahkan: {e}", "error")
    all_items = sorted(engine.heritage_individuals.values(), key=lambda x: x["nama"])
    return render_template("admin_ontologi_form.html",
                           action="tambah", item=None, options=ONTOLOGY_OPTIONS, all_items=all_items)

@app.route("/admin/ontologi/<path:ind_id>/edit", methods=["GET","POST"])
@login_required
def admin_ontologi_edit(ind_id):
    """Edit an existing individual in the OWL ontology."""
    if ind_id not in engine.heritage_individuals: abort(404)
    item = engine.heritage_individuals[ind_id]

    if request.method == "POST":
        try:
            data = normalize_form_data(_form_to_data(request))
            update_individual(OWL_PATH, ind_id, data)
            # Handle new image uploads
            foto_files = request.files.getlist("foto")
            source_map = {i: request.form.get(f"foto_source_{i}", "").strip()
                          for i in range(len(foto_files))}
            _save_heritage_images(ind_id, foto_files, source_map)
            reload_engine()
            flash(f"Peninggalan \"{data['nama']}\" berhasil diperbarui.", "success")
            return redirect(url_for("admin_ontologi"))
        except Exception as e:
            logger.error(f"ontologi_edit: {e}")
            flash(f"Gagal memperbarui: {e}", "error")
    all_items = sorted(engine.heritage_individuals.values(), key=lambda x: x["nama"])
    return render_template("admin_ontologi_form.html",
                           action="edit", item=item, options=ONTOLOGY_OPTIONS, all_items=all_items)

@app.route("/admin/ontologi/<path:ind_id>/delete", methods=["POST"])
@login_required
def admin_ontologi_delete(ind_id):
    """Delete an individual from the OWL ontology."""
    if ind_id not in engine.heritage_individuals: abort(404)
    nama = engine.heritage_individuals[ind_id]["nama"]
    try:
        delete_individual(OWL_PATH, ind_id)
        # Remove heritage images for this object
        img_dir = os.path.join(IMAGES_HERITAGE, ind_id)
        if os.path.isdir(img_dir):
            import shutil
            shutil.rmtree(img_dir)
        reload_engine()
        flash(f"Peninggalan \"{nama}\" berhasil dihapus dari ontologi.", "success")
    except Exception as e:
        logger.error(f"ontologi_delete: {e}")
        flash(f"Gagal menghapus: {e}", "error")
    return redirect(url_for("admin_ontologi"))

@app.route("/admin/ontologi/<path:ind_id>/hapus-foto/<filename>", methods=["POST"])
@login_required
def admin_ontologi_hapus_foto(ind_id, filename):
    """Delete one image from a heritage object."""
    fp = os.path.join(IMAGES_HERITAGE, ind_id, secure_filename(filename))
    if os.path.exists(fp): os.remove(fp)
    flash("Foto berhasil dihapus.", "success")
    return redirect(url_for("admin_ontologi_edit", ind_id=ind_id))



@app.route("/api/heritage/<path:ind_id>/hapus-foto", methods=["POST"])
@login_required
def api_hapus_foto(ind_id):
    """AJAX: delete one photo from a heritage object."""
    if ind_id not in engine.heritage_individuals:
        return jsonify({"ok": False, "error": "Object not found"}), 404
    filename = (request.json or {}).get("filename", "")
    if not filename:
        return jsonify({"ok": False, "error": "No filename"}), 400
    safe = secure_filename(filename)
    fp = os.path.join(IMAGES_HERITAGE, ind_id, safe)
    sources = _get_sources(ind_id)
    if safe in sources:
        del sources[safe]
        _save_sources(ind_id, sources)
    if os.path.exists(fp):
        os.remove(fp)
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "File not found"}), 404

# ── Helpers ──────────────────────────────────────────────────
def _form_to_data(req) -> dict:
    return {
        "nama":           req.form.get("nama","").strip(),
        "kategori":       req.form.getlist("kategori"),
        "periode":        req.form.getlist("periode"),
        "fungsi":         req.form.getlist("fungsi"),
        "fungsiKini":     req.form.getlist("fungsiKini"),
        "kondisi":        req.form.getlist("kondisi"),
        "bahan":          req.form.getlist("bahan"),
        "status":         req.form.getlist("status"),
        "dibangunOleh":   req.form.getlist("dibangunOleh"),
        "dimilikiOleh":   req.form.getlist("dimilikiOleh"),
        "dikelolaOleh":   req.form.getlist("dikelolaOleh"),
        "alamat":         req.form.get("alamat","").strip(),
        "lat":            req.form.get("lat","").strip() or None,
        "lon":            req.form.get("lon","").strip() or None,
        "elevasi":        req.form.get("elevasi","").strip() or None,
        "luas":           req.form.get("luas","").strip() or None,
        "panjang":        req.form.get("panjang","").strip() or None,
        "lebar":          req.form.get("lebar","").strip() or None,
        "tinggi":         req.form.get("tinggi","").strip() or None,
        "kabupaten":      req.form.get("kabupaten","").strip(),
        "bagianDari":     req.form.get("bagianDari","").strip() or None,
        "tahunPembangunan": req.form.get("tahunPembangunan","").strip() or None,
        "namaLain":       req.form.get("namaLain","").strip() or None,
    }

def _save_heritage_images(ind_id: str, files, source_map: dict = None):
    """Save uploaded images to static/images/heritage/{ind_id}/
    source_map: optional {index: source_string} keyed by file order (0-based)
    """
    if not files: return
    img_dir = os.path.join(IMAGES_HERITAGE, ind_id)
    os.makedirs(img_dir, exist_ok=True)
    existing = len([f for f in os.listdir(img_dir)
                    if f.rsplit(".",1)[-1].lower() in ALLOWED_EXT])
    sources = _get_sources(ind_id)
    saved = 0
    for i, f in enumerate(files):
        if existing + saved >= 5: break  # max 5 images per object
        if not (f and f.filename and allowed_file(f.filename)): continue
        ext   = f.filename.rsplit(".",1)[1].lower()
        fname = secure_filename(f"{ind_id}_{existing+saved+1}.{ext}")
        f.save(os.path.join(img_dir, fname))
        src = (source_map or {}).get(i, "")
        if src:
            sources[fname] = src
        saved += 1
    if sources:
        _save_sources(ind_id, sources)


def _get_sources(ind_id: str) -> dict:
    """Read sources.json for a heritage object. Returns {filename: source}."""
    path = os.path.join(IMAGES_HERITAGE, ind_id, "sources.json")
    if os.path.isfile(path):
        try:
            import json as _json
            return _json.loads(open(path, encoding="utf-8").read())
        except Exception:
            return {}
    return {}

def _save_sources(ind_id: str, sources: dict):
    """Write sources.json for a heritage object."""
    import json as _json
    img_dir = os.path.join(IMAGES_HERITAGE, ind_id)
    os.makedirs(img_dir, exist_ok=True)
    with open(os.path.join(img_dir, "sources.json"), "w", encoding="utf-8") as f:
        _json.dump(sources, f, ensure_ascii=False, indent=2)


@app.route("/admin/ontologi/dari-usulan/<sub_id>")
@login_required
def admin_ontologi_dari_usulan(sub_id):
    """Pre-fill the add-individual form from a verified usulan."""
    path = os.path.join(SUBMISSIONS_DIR, f"{sub_id}.json")
    if not os.path.exists(path): abort(404)
    with open(path, encoding="utf-8") as f:
        sub = json.load(f)
    # Map usulan fields to ontology form fields
    prefill = {
        "nama":      sub.get("nama",""),
        "kategori":  [sub["kategori"]]   if sub.get("kategori")  else [],
        "periode":   [sub["periode"]]    if sub.get("periode")   else [],
        "fungsi":    [sub["fungsi"]]     if sub.get("fungsi")    else [],
        "kondisi":   [sub["kondisi"]]    if sub.get("kondisi")   else [],
        "bahan":     sub.get("bahan",    []),
        "alamat":    sub.get("alamat",   ""),
        "lat":       sub.get("lat",      ""),
        "lon":       sub.get("lon",      ""),
    }
    all_items = sorted(engine.heritage_individuals.values(), key=lambda x: x["nama"])
    return render_template("admin_ontologi_form.html",
                           action="tambah", item=None,
                           options=ONTOLOGY_OPTIONS, prefill=prefill,
                           all_items=all_items, from_usulan=sub_id)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
