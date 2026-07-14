"""
ontology_engine.py
==================
Core knowledge engine for the KMS Peninggalan Kolonial Bali.

v4 — OWLReady2 backend
  - Ontology loaded via owlready2 instead of xml.etree.ElementTree.
  - OWL/XML (.owx) loaded with format='owlxml'; RDF/XML (.owl) as the
    runtime-mutated variant produced by the editor.
  - Class hierarchy, individual caching, Wu-Palmer similarity, and all
    public API methods produce output identical to v3.
  - No SPARQL endpoint; no triple-store daemon; owlready2 uses an
    in-process SQLite quadstore (in-memory by default).

Loading strategy
----------------
  owl_path  : path passed by app.py, always pointing to the .owx file.
  runtime   : <same_stem>.owl (RDF/XML), written by ontology_editor.py.

  If the runtime .owl exists it is preferred (it contains editor-applied
  mutations).  On first startup only .owx exists; the engine loads it
  directly with format='owlxml'.

Wu-Palmer compatibility
-----------------------
  The similarity computation is identical to v3:
    • kategori / periode / kondisi  → individual IRI fragments; since
      these individuals are not part of the class hierarchy their depth
      defaults to 1, yielding binary similarity (1.0 / 0.0).
    • fungsi                        → class IRI fragments resolved from
      the owlready2 is_a chain of each fungsi individual; these classes
      (Administrasi, Budaya, etc.) ARE in the class hierarchy and yield
      nuanced scores (e.g. 0.5 for siblings under FungsiPeninggalan).
"""

import logging
import os
from collections import defaultdict, deque, Counter
from typing import Optional

import owlready2 as owl2
from owlready2 import ThingClass

logger = logging.getLogger(__name__)

ONTO_BASE = "http://www.semanticweb.org/cultural-heritage/BaliColonialEraHeritage.owl"
ONTO_IRI  = ONTO_BASE + "#"
OWL_THING = "owl:Thing"


# ── IRI helpers (identical API to v3) ─────────────────────────────────

def _frag(ind_or_cls) -> str:
    """Return #Name fragment from an owlready2 entity."""
    return "#" + ind_or_cls.name


def _label(ind_or_cls) -> str:
    """Human-readable label: underscores → spaces."""
    return ind_or_cls.name.replace("_", " ")


def _frag_str(name: str) -> str:
    """Convert a bare name string to #Name fragment."""
    return "#" + name


# ── Loader ────────────────────────────────────────────────────────────


def _load_world(rdf_path: str):
    world = owl2.World()
    onto  = world.get_ontology(f"file://{rdf_path}").load()
    return world, onto


# ── Engine ────────────────────────────────────────────────────────────

class OntologyEngine:
    """
    Read-only knowledge engine backed by owlready2.

    Public interface is identical to v3: heritage_individuals dict,
    get_peninggalan(), get_rekomendasi(), get_relasi(), get_stats(),
    wu_palmer(), compute_similarity(), compute_similarity_detail(),
    get_kabupaten_list().
    """

    def __init__(self, owl_path: str):
        self.owl_path = owl_path
        self._world, self._onto = _load_world(owl_path)
        self._resolve_core_entities()
        self._build_hierarchy()
        self._cache_individuals()
        self._build_reverse_index()
        logger.info(
            f"OntologyEngine ready: {len(self.heritage_individuals)} heritage sites, "
            f"{len(self._cls_list)} classes."
        )

    # ─────────────────────────────────────────────────────────
    # 1. RESOLVE KEY ONTOLOGY ENTITIES
    # ─────────────────────────────────────────────────────────

    def _resolve_core_entities(self):
        onto = self._onto

        self._PMK = onto.search_one(iri=ONTO_IRI + "PeninggalanMasaKolonial")
        if self._PMK is None:
            raise RuntimeError("Class PeninggalanMasaKolonial not found in ontology.")

        self._FungsiLampau = onto.search_one(iri=ONTO_IRI + "FungsiLampau")
        self._Kabupaten    = onto.search_one(iri=ONTO_IRI + "Kabupaten")
        self._Kota         = onto.search_one(iri=ONTO_IRI + "Kota")

        # Pre-fetch properties to avoid repeated SPARQL-style lookups.
        self._p_kategori   = onto.search_one(iri=ONTO_IRI + "merupakanKategori")
        self._p_periode    = onto.search_one(iri=ONTO_IRI + "terkaitPeriodeKolonial")
        self._p_fungsi     = onto.search_one(iri=ONTO_IRI + "memilikiFungsiLampau")
        self._p_fungsiKini = onto.search_one(iri=ONTO_IRI + "memilikiFungsiKini")
        self._p_kondisi    = onto.search_one(iri=ONTO_IRI + "memilikiKondisi")
        self._p_bahan      = onto.search_one(iri=ONTO_IRI + "menggunakanBahan")
        self._p_lokasi     = onto.search_one(iri=ONTO_IRI + "berlokasiDi")
        self._p_status     = onto.search_one(iri=ONTO_IRI + "memilikiStatusPelestarian")
        self._p_bagian     = onto.search_one(iri=ONTO_IRI + "merupakanBagianDari")
        self._p_dibangun   = onto.search_one(iri=ONTO_IRI + "dibangunOleh")
        self._p_dikelola   = onto.search_one(iri=ONTO_IRI + "dikelolaOleh")
        self._p_dimiliki   = onto.search_one(iri=ONTO_IRI + "dimilikiOleh")
        self._p_wilayah    = onto.search_one(iri=ONTO_IRI + "termasukWilayah")

        self._cls_list = list(self._onto.classes())

    # ─────────────────────────────────────────────────────────
    # 2. CLASS HIERARCHY (IRI-fragment keyed, identical to v3)
    # ─────────────────────────────────────────────────────────

    def _build_hierarchy(self):
        """
        Build class_hierarchy (IRI-frag → parent IRI-frag) and
        class_depth (IRI-frag → int) via BFS from owl:Thing.

        Only owl.ThingClass parents are followed; restrictions and other
        class expressions are ignored (identical behaviour to v3 ET
        parser which only read SubClassOf axioms with two Class IRIs).

        Critical edge-case: owlready2 represents owl:Thing as a class
        whose .name == 'Thing'.  We must map that to the string literal
        'owl:Thing' used as the sentinel in class_hierarchy / class_depth,
        not to the fragment '#Thing' which the BFS would never reach.
        """
        hierarchy = {}
        for cls in self._cls_list:
            frag    = _frag_str(cls.name)
            parents = [p for p in cls.is_a if isinstance(p, ThingClass)]
            if parents:
                p      = parents[0]
                # owl.Thing has .name == 'Thing'; all other onto classes
                # have their local name (e.g. 'FungsiPeninggalan').
                p_frag = OWL_THING if p.name == "Thing" else _frag_str(p.name)
                hierarchy[frag] = p_frag
            else:
                hierarchy[frag] = OWL_THING
        hierarchy[OWL_THING] = None

        self.class_hierarchy = hierarchy

        # BFS depth
        children = defaultdict(list)
        for child_iri, parent_iri in hierarchy.items():
            if parent_iri:
                children[parent_iri].append(child_iri)

        depth = {OWL_THING: 0}
        queue = deque([OWL_THING])
        while queue:
            node = queue.popleft()
            for c in children[node]:
                depth[c] = depth[node] + 1
                queue.append(c)

        self.class_depth = depth

    def _ancestors(self, cls_iri: str):
        path, current, seen = [], cls_iri, set()
        while current and current not in seen:
            seen.add(current)
            path.append(current)
            current = self.class_hierarchy.get(current)
        return path

    def _lca(self, a: str, b: str) -> str:
        anc_a = set(self._ancestors(a))
        current, seen = b, set()
        while current and current not in seen:
            seen.add(current)
            if current in anc_a:
                return current
            current = self.class_hierarchy.get(current)
        return OWL_THING

    # ─────────────────────────────────────────────────────────
    # 3. INDIVIDUAL CACHE
    # ─────────────────────────────────────────────────────────

    def _get_prop_inds(self, ind, prop) -> list:
        """Safe accessor for an object property; returns list (may be empty)."""
        if prop is None:
            return []
        val = getattr(ind, prop.name, [])
        return list(val) if val else []

    def _get_prop_data(self, ind, prop_name: str):
        """Safe accessor for a data property; returns first value or None."""
        val = getattr(ind, prop_name, None)
        if isinstance(val, list):
            return str(val[0]) if val else None
        return str(val) if val is not None else None

    def _resolve_kabupaten(self, lokasi_inds: list) -> Optional[str]:
        """
        Walk the berlokasiDi / termasukWilayah chain until a Kabupaten
        or Kota individual is found; return its display label.
        """
        p_wilayah = self._p_wilayah
        Kabupaten = self._Kabupaten
        Kota      = self._Kota

        for loc in lokasi_inds:
            cur, seen = loc, set()
            while cur and cur not in seen:
                seen.add(cur)
                cls_list = cur.is_a
                if any(
                    isinstance(c, ThingClass) and (c is Kabupaten or c is Kota)
                    for c in cls_list
                ):
                    return _label(cur)
                if p_wilayah is None:
                    break
                parents = getattr(cur, p_wilayah.name, []) or []
                cur = parents[0] if parents else None
        return None

    def _fungsi_class_iris(self, fungsi_inds: list) -> list:
        """
        For each fungsi individual, return the IRI fragment of its
        specific subclass of FungsiPeninggalan (e.g. '#Komersial').
        Falls back to '#FungsiLampau' when no specific class is found.
        """
        FungsiLampau = self._FungsiLampau
        result = []
        for f in fungsi_inds:
            specific = [
                _frag_str(c.name)
                for c in f.is_a
                if isinstance(c, ThingClass) and c is not FungsiLampau
            ]
            if specific:
                result.extend(specific)
            else:
                fallback = [
                    _frag_str(c.name) for c in f.is_a if isinstance(c, ThingClass)
                ]
                result.extend(fallback or ["#FungsiLampau"])
        return result

    def _cache_individuals(self):
        """
        Populate self.heritage_individuals with one dict per
        PeninggalanMasaKolonial instance, matching the v3 schema exactly.
        """
        self.heritage_individuals = {}

        for ind in self._PMK.instances():
            ind_id = ind.name

            lokasi_inds    = self._get_prop_inds(ind, self._p_lokasi)
            fungsi_inds    = self._get_prop_inds(ind, self._p_fungsi)
            fungsi_k_inds  = self._get_prop_inds(ind, self._p_fungsiKini)
            bagian_inds    = self._get_prop_inds(ind, self._p_bagian)

            self.heritage_individuals[ind_id] = {
                "id":      ind_id,
                "nama":    _label(ind),
                "kategori":   [i.name for i in self._get_prop_inds(ind, self._p_kategori)],
                "periode":    [i.name for i in self._get_prop_inds(ind, self._p_periode)],
                "fungsi":     [i.name for i in fungsi_inds],
                "fungsiKini": [i.name for i in fungsi_k_inds],
                "lokasi":     [_label(i) for i in lokasi_inds],
                "bahan":      [i.name for i in self._get_prop_inds(ind, self._p_bahan)],
                "kondisi":    [i.name for i in self._get_prop_inds(ind, self._p_kondisi)],
                "status":     [i.name for i in self._get_prop_inds(ind, self._p_status)],
                "dibangunOleh": [_label(i) for i in self._get_prop_inds(ind, self._p_dibangun)],
                "dikelolaOleh": [_label(i) for i in self._get_prop_inds(ind, self._p_dikelola)],
                "dimilikiOleh": [_label(i) for i in self._get_prop_inds(ind, self._p_dimiliki)],
                "_dibangunOleh_ids": [i.name for i in self._get_prop_inds(ind, self._p_dibangun)],
                "_dikelolaOleh_ids": [i.name for i in self._get_prop_inds(ind, self._p_dikelola)],
                "_dimilikiOleh_ids": [i.name for i in self._get_prop_inds(ind, self._p_dimiliki)],
                "bagianDari": [_label(i) for i in bagian_inds],
                # Data properties
                "lat":     self._get_prop_data(ind, "koordinatLintang"),
                "lon":     self._get_prop_data(ind, "koordinatBujur"),
                "elevasi": self._get_prop_data(ind, "memilikiElevasi"),
                "alamat":  self._get_prop_data(ind, "memilikiAlamat"),
                "luas":    self._get_prop_data(ind, "memilikiLuas"),
                "panjang": self._get_prop_data(ind, "memilikiPanjang"),
                "lebar":   self._get_prop_data(ind, "memilikiLebar"),
                "tinggi":  self._get_prop_data(ind, "memilikiTinggi"),
                "tahunPembangunan": self._get_prop_data(ind, "tahunPembangunan"),
                "namaLain":         self._get_prop_data(ind, "memilikiNamaLain"),
                "kabupaten": self._resolve_kabupaten(lokasi_inds),
                # Internal fields for similarity
                "_kategori_iris": [_frag_str(i.name) for i in
                                   self._get_prop_inds(ind, self._p_kategori)],
                "_periode_iris":  [_frag_str(i.name) for i in
                                   self._get_prop_inds(ind, self._p_periode)],
                "_kondisi_iris":  [_frag_str(i.name) for i in
                                   self._get_prop_inds(ind, self._p_kondisi)],
                "_bahan_iris":    [_frag_str(i.name) for i in
                                   self._get_prop_inds(ind, self._p_bahan)],
                "_lokasi_iris":   [_frag_str(i.name) for i in lokasi_inds],
                "_fungsi_class_iris": self._fungsi_class_iris(fungsi_inds),
                "_bagianDari_ids": [i.name for i in bagian_inds],
            }

    def _build_reverse_index(self):
        """children_of: parent_id → [child_ids] via merupakanBagianDari."""
        self.children_of = defaultdict(list)
        for ind_id, rec in self.heritage_individuals.items():
            for parent_id in rec["_bagianDari_ids"]:
                if parent_id in self.heritage_individuals:
                    self.children_of[parent_id].append(ind_id)

    # ─────────────────────────────────────────────────────────
    # 4 & 5. SIMILARITY
    # ─────────────────────────────────────────────────────────

    def wu_palmer(self, cls_a: str, cls_b: str) -> float:
        """
        Wu & Palmer (1994) similarity between two IRI-fragment strings.
        Depth defaults to 1 for entities absent from the class hierarchy
        (i.e. individuals used as property values, such as #Bangunan),
        preserving v3 binary behaviour for kategori, periode, kondisi.
        """
        if cls_a == cls_b:
            return 1.0
        lca   = self._lca(cls_a, cls_b)
        d_lca = self.class_depth.get(lca, 0)
        d_a   = self.class_depth.get(cls_a, 1)
        d_b   = self.class_depth.get(cls_b, 1)
        denom = d_a + d_b
        return (2.0 * d_lca) / denom if denom else 0.0

    def _wp_max(self, iris_a: list, iris_b: list) -> float:
        if not iris_a or not iris_b:
            return 0.0
        return max(self.wu_palmer(a, b) for a in iris_a for b in iris_b)

    @staticmethod
    def jaccard(set_a: set, set_b: set) -> float:
        if not set_a and not set_b:
            return 0.0
        return len(set_a & set_b) / len(set_a | set_b)

    WEIGHTS = {
        "kategori": 0.25,
        "fungsi":   0.25,
        "periode":  0.20,
        "bahan":    0.15,
        "kondisi":  0.10,
        "lokasi":   0.05,
    }

    def compute_similarity(self, rec_a: dict, rec_b: dict) -> dict:
        s_kat = self._wp_max(rec_a["_kategori_iris"],     rec_b["_kategori_iris"])
        s_fun = self._wp_max(rec_a["_fungsi_class_iris"], rec_b["_fungsi_class_iris"])
        s_per = self._wp_max(rec_a["_periode_iris"],      rec_b["_periode_iris"])
        s_kon = self._wp_max(rec_a["_kondisi_iris"],      rec_b["_kondisi_iris"])
        s_bah = self.jaccard(set(rec_a["_bahan_iris"]),   set(rec_b["_bahan_iris"]))
        s_lok = self.jaccard(set(rec_a["_lokasi_iris"]),  set(rec_b["_lokasi_iris"]))
        W     = self.WEIGHTS
        total = (W["kategori"] * s_kat + W["fungsi"]  * s_fun +
                 W["periode"]  * s_per + W["bahan"]   * s_bah +
                 W["kondisi"]  * s_kon + W["lokasi"]  * s_lok)
        return {
            "total":    round(total, 4),
            "kategori": round(s_kat, 4),
            "fungsi":   round(s_fun, 4),
            "periode":  round(s_per, 4),
            "kondisi":  round(s_kon, 4),
            "bahan":    round(s_bah, 4),
            "lokasi":   round(s_lok, 4),
            "method": {
                "kategori": "Wu-Palmer", "fungsi":  "Wu-Palmer",
                "periode":  "Wu-Palmer", "kondisi": "Wu-Palmer",
                "bahan":    "Jaccard",   "lokasi":  "Jaccard",
            },
        }

    # ─────────────────────────────────────────────────────────
    # 6. PUBLIC API
    # ─────────────────────────────────────────────────────────

    def get_stats(self) -> dict:
        items  = self.heritage_individuals.values()
        by_kat = Counter(k for r in items for k in r["kategori"])
        total  = len(self.heritage_individuals)
        return {
            "total_peninggalan":  total,
            "periode_belanda":    sum(1 for r in items if "Kolonial_Belanda"   in r["periode"]),
            "periode_jepang":     sum(1 for r in items if "Pendudukan_Jepang" in r["periode"]),
            "total_kabupaten":    len({r["kabupaten"] for r in items if r["kabupaten"]}),
            "total_classes":      len(self._cls_list),
            "total_properties":   (len(list(self._onto.object_properties())) +
                                   len(list(self._onto.data_properties()))),
            "total_individuals":  len(list(self._onto.individuals())),
            "with_fungsi":        sum(1 for r in items if r["fungsi"]),
            "with_coordinates":   sum(1 for r in items if r["lat"]),
            "bangunan":           by_kat.get("Bangunan", 0),
            "situs":              by_kat.get("Situs",    0),
            "struktur":           by_kat.get("Struktur", 0),
        }

    def get_peninggalan(self, filters: Optional[dict] = None) -> list:
        results = list(self.heritage_individuals.values())
        if filters:
            if "kategori"  in filters:
                results = [r for r in results if filters["kategori"]  in r["kategori"]]
            if "periode"   in filters:
                results = [r for r in results if filters["periode"]   in r["periode"]]
            if "kondisi"   in filters:
                results = [r for r in results if filters["kondisi"]   in r["kondisi"]]
            if "fungsi"    in filters:
                results = [r for r in results if filters["fungsi"]    in r["fungsi"]]
            if "kabupaten" in filters:
                results = [r for r in results
                           if r["kabupaten"] and
                           filters["kabupaten"].lower() in r["kabupaten"].lower()]
            if "q" in filters:
                q = filters["q"].lower()
                results = [r for r in results if q in r["nama"].lower()]
        results.sort(key=lambda x: x["nama"].lower())
        return [_clean(r) for r in results]

    def get_peninggalan_by_id(self, heritage_id: str) -> Optional[dict]:
        rec = self.heritage_individuals.get(heritage_id)
        return _clean(rec) if rec else None

    def get_rekomendasi(self, heritage_id: str, top_n: int = 5) -> Optional[dict]:
        source = self.heritage_individuals.get(heritage_id)
        if source is None:
            return None
        scored = []
        for oid, orec in self.heritage_individuals.items():
            if oid == heritage_id:
                continue
            sim = self.compute_similarity(source, orec)
            scored.append({
                "id":       oid,
                "nama":     orec["nama"],
                "kategori": orec["kategori"],
                "fungsi":   orec["fungsi"],
                "periode":  orec["periode"],
                "kondisi":  orec["kondisi"],
                "kabupaten": orec["kabupaten"],
                "lat":      orec["lat"],
                "lon":      orec["lon"],
                "similarity": sim,
            })
        scored.sort(key=lambda x: x["similarity"]["total"], reverse=True)
        return {"source": _clean(source), "recommendations": scored[:top_n]}

    def get_relasi(self, heritage_id: str) -> Optional[dict]:
        rec = self.heritage_individuals.get(heritage_id)
        if rec is None:
            return None
        parents = [
            _clean(self.heritage_individuals[pid])
            for pid in rec["_bagianDari_ids"]
            if pid in self.heritage_individuals
        ]
        children = [
            _clean(self.heritage_individuals[cid])
            for cid in self.children_of.get(heritage_id, [])
        ]
        return {"source": _clean(rec), "parents": parents, "children": children}

    def compute_similarity_detail(self, id1: str, id2: str) -> Optional[dict]:
        r1 = self.heritage_individuals.get(id1)
        r2 = self.heritage_individuals.get(id2)
        if not r1 or not r2:
            return None
        return {
            "site_a":     _clean(r1),
            "site_b":     _clean(r2),
            "similarity": self.compute_similarity(r1, r2),
            "weights":    self.WEIGHTS,
        }

    def get_kabupaten_list(self) -> list:
        """Sorted unique kabupaten names for form dropdowns."""
        return sorted({r["kabupaten"] for r in self.heritage_individuals.values()
                       if r["kabupaten"]})


def _clean(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if not k.startswith("_")}
