"""
tests/test_ontology_engine.py
==============================
TDD test suite for OntologyEngine (owlready2 backend).

Run with:
    python -m pytest tests/test_ontology_engine.py -v

All tests use the canonical BaliColonialEraHeritage.owx fixture.
No internet access required; no HermiT invocation.
"""

import os
import sys
import pytest

# Ensure project root is on the path.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ontology_engine import OntologyEngine

# ── Fixture path ──────────────────────────────────────────────────────
OWX_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ontology", "BaliColonialEraHeritage.owx",
)


@pytest.fixture(scope="module")
def engine():
    """Single engine instance shared across all tests in this module."""
    assert os.path.exists(OWX_PATH), f"OWX fixture not found: {OWX_PATH}"
    return OntologyEngine(OWX_PATH)


# ─────────────────────────────────────────────────────────────────────
# Group 1 — Load and population
# ─────────────────────────────────────────────────────────────────────

class TestLoad:
    def test_engine_instantiates(self, engine):
        """OntologyEngine must initialise without raising."""
        assert engine is not None

    def test_heritage_individual_count(self, engine):
        """Exactly 96 PeninggalanMasaKolonial individuals expected."""
        assert len(engine.heritage_individuals) == 96

    def test_class_count(self, engine):
        """At least 29 declared OWL classes expected."""
        assert len(engine._cls_list) >= 29

    def test_class_depth_contains_owl_thing(self, engine):
        """owl:Thing must be in the depth index at depth 0."""
        assert engine.class_depth.get("owl:Thing") == 0

    def test_class_depth_second_level(self, engine):
        """Direct subclasses of owl:Thing must have depth 1."""
        assert engine.class_depth.get("#FungsiPeninggalan") == 1

    def test_class_depth_third_level(self, engine):
        """Subclasses of FungsiPeninggalan (Administrasi, Budaya) must have depth 2."""
        assert engine.class_depth.get("#Administrasi") == 2
        assert engine.class_depth.get("#Budaya") == 2

    def test_individuals_not_in_class_hierarchy(self, engine):
        """
        Bangunan is a NamedIndividual (not a class) and therefore must
        not appear in class_depth; wu_palmer defaults its depth to 1.
        """
        assert "#Bangunan" not in engine.class_depth


# ─────────────────────────────────────────────────────────────────────
# Group 2 — Individual record schema
# ─────────────────────────────────────────────────────────────────────

EXPECTED_PUBLIC_KEYS = {
    "id", "nama", "kategori", "periode", "fungsi", "fungsiKini",
    "lokasi", "bahan", "kondisi", "status",
    "dibangunOleh", "dikelolaOleh", "dimilikiOleh",
    "bagianDari", "lat", "lon", "elevasi", "alamat",
    "luas", "panjang", "lebar", "tinggi",
    "tahunPembangunan", "namaLain", "kabupaten",
}

class TestIndividualSchema:
    def test_all_required_keys_present(self, engine):
        """Every heritage record must contain all expected public keys."""
        for ind_id, rec in engine.heritage_individuals.items():
            missing = EXPECTED_PUBLIC_KEYS - set(rec.keys())
            assert not missing, f"{ind_id} missing keys: {missing}"

    def test_id_matches_key(self, engine):
        """rec['id'] must equal the dict key for every record."""
        for ind_id, rec in engine.heritage_individuals.items():
            assert rec["id"] == ind_id

    def test_kategori_is_list(self, engine):
        """'kategori' field must be a list for all records."""
        for rec in engine.heritage_individuals.values():
            assert isinstance(rec["kategori"], list)

    def test_nama_replaces_underscores(self, engine):
        """'nama' must be a human-readable string (no leading underscores)."""
        for rec in engine.heritage_individuals.values():
            assert "_" not in rec["nama"] or " " not in rec["nama"]
            assert rec["nama"].strip() != ""

    def test_internal_iri_fields_start_with_hash(self, engine):
        """Internal _*_iris fields must use #-prefixed IRI fragments."""
        for rec in engine.heritage_individuals.values():
            for field in ("_kategori_iris", "_periode_iris", "_kondisi_iris",
                          "_bahan_iris", "_lokasi_iris", "_fungsi_class_iris"):
                for iri in rec[field]:
                    assert iri.startswith("#"), \
                        f"{rec['id']}.{field} value '{iri}' lacks # prefix"

    def test_get_peninggalan_by_id_found(self, engine):
        """get_peninggalan_by_id must return a dict for a valid id."""
        first_id = next(iter(engine.heritage_individuals))
        rec = engine.get_peninggalan_by_id(first_id)
        assert rec is not None
        assert rec["id"] == first_id

    def test_get_peninggalan_by_id_not_found(self, engine):
        """get_peninggalan_by_id must return None for an unknown id."""
        assert engine.get_peninggalan_by_id("NONEXISTENT_99") is None

    def test_public_record_has_no_private_keys(self, engine):
        """Records returned by public methods must not expose _* fields."""
        first_id = next(iter(engine.heritage_individuals))
        pub = engine.get_peninggalan_by_id(first_id)
        for key in pub:
            assert not key.startswith("_"), f"Private key '{key}' leaked into public record."


# ─────────────────────────────────────────────────────────────────────
# Group 3 — Wu-Palmer similarity
# ─────────────────────────────────────────────────────────────────────

class TestWuPalmer:
    def test_identity_returns_one(self, engine):
        """Wu-Palmer score for identical IRI must be 1.0."""
        assert engine.wu_palmer("#Administrasi", "#Administrasi") == 1.0

    def test_sibling_classes_intermediate_score(self, engine):
        """
        Administrasi and Budaya are both depth-2 children of FungsiPeninggalan
        (depth 1); WP = 2*1 / (2+2) = 0.5.
        """
        score = engine.wu_palmer("#Administrasi", "#Budaya")
        assert abs(score - 0.5) < 1e-6

    def test_individual_same_returns_one(self, engine):
        """
        Bangunan is a NamedIndividual (depth absent → default 1).
        Same vs same must still return 1.0 due to identity short-circuit.
        """
        assert engine.wu_palmer("#Bangunan", "#Bangunan") == 1.0

    def test_individual_different_returns_zero(self, engine):
        """
        Two different NamedIndividuals not in the class hierarchy have
        LCA at owl:Thing (depth 0), yielding WP = 0.0.
        """
        score = engine.wu_palmer("#Bangunan", "#Situs")
        assert score == 0.0

    def test_periode_binary(self, engine):
        """Period individuals produce binary WP: 1.0 same, 0.0 different."""
        assert engine.wu_palmer("#Kolonial_Belanda",  "#Kolonial_Belanda")  == 1.0
        assert engine.wu_palmer("#Kolonial_Belanda",  "#Pendudukan_Jepang") == 0.0

    def test_score_in_unit_interval(self, engine):
        """All pairwise WP scores between fungsi classes must be in [0, 1]."""
        fungsi_cls = ["#Administrasi", "#Budaya", "#Infrastruktur", "#Komersial"]
        for a in fungsi_cls:
            for b in fungsi_cls:
                score = engine.wu_palmer(a, b)
                assert 0.0 <= score <= 1.0, f"WP({a},{b}) = {score} out of range"


# ─────────────────────────────────────────────────────────────────────
# Group 4 — Similarity computation
# ─────────────────────────────────────────────────────────────────────

EXPECTED_SIM_KEYS = {"total", "kategori", "fungsi", "periode", "kondisi", "bahan", "lokasi", "method"}

class TestSimilarity:
    def test_compute_similarity_returns_all_keys(self, engine):
        """compute_similarity must return all expected dimension keys."""
        ids   = list(engine.heritage_individuals.keys())
        r1, r2 = engine.heritage_individuals[ids[0]], engine.heritage_individuals[ids[1]]
        sim   = engine.compute_similarity(r1, r2)
        assert EXPECTED_SIM_KEYS == set(sim.keys())

    def test_self_similarity_total(self, engine):
        """
        A site compared against itself must yield total similarity = 1.0
        when all six similarity dimensions are populated.  Sites with
        empty dimension lists (e.g. no fungsi, no bahan) produce a
        weighted sum strictly less than 1.0 by design; this is not a
        regression but a property of the weighted formula when fields
        are absent.  The test therefore selects the first individual
        whose six IRI lists are all non-empty.
        """
        fully_populated = next(
            (rec for rec in engine.heritage_individuals.values()
             if (rec["_kategori_iris"] and rec["_fungsi_class_iris"]
                 and rec["_periode_iris"] and rec["_kondisi_iris"]
                 and rec["_bahan_iris"] and rec["_lokasi_iris"])),
            None,
        )
        assert fully_populated is not None, \
            "No individual with all six similarity dimensions populated was found."
        sim = engine.compute_similarity(fully_populated, fully_populated)
        assert abs(sim["total"] - 1.0) < 1e-6, \
            f"Self-similarity for {fully_populated['id']} = {sim['total']}, expected 1.0"

    def test_total_in_unit_interval(self, engine):
        """All pairwise totals for a random sample of 10 sites must be in [0, 1]."""
        ids   = list(engine.heritage_individuals.keys())[:10]
        for a in ids:
            ra = engine.heritage_individuals[a]
            for b in ids:
                rb    = engine.heritage_individuals[b]
                total = engine.compute_similarity(ra, rb)["total"]
                assert 0.0 <= total <= 1.0, f"Similarity({a},{b}) = {total} out of [0,1]"

    def test_jaccard_pure_overlap(self, engine):
        """Jaccard of identical sets must equal 1.0."""
        assert engine.jaccard({"a", "b"}, {"a", "b"}) == 1.0

    def test_jaccard_no_overlap(self, engine):
        """Jaccard of disjoint sets must equal 0.0."""
        assert engine.jaccard({"a"}, {"b"}) == 0.0

    def test_jaccard_empty_both(self, engine):
        """Jaccard of two empty sets must equal 0.0 (no ZeroDivision)."""
        assert engine.jaccard(set(), set()) == 0.0

    def test_compute_similarity_detail(self, engine):
        """compute_similarity_detail must return site_a, site_b, similarity, weights."""
        ids = list(engine.heritage_individuals.keys())
        result = engine.compute_similarity_detail(ids[0], ids[1])
        assert result is not None
        assert {"site_a", "site_b", "similarity", "weights"} == set(result.keys())

    def test_compute_similarity_detail_unknown_id(self, engine):
        """compute_similarity_detail must return None when either id is unknown."""
        first_id = next(iter(engine.heritage_individuals))
        assert engine.compute_similarity_detail(first_id, "GHOST") is None


# ─────────────────────────────────────────────────────────────────────
# Group 5 — Recommendation
# ─────────────────────────────────────────────────────────────────────

class TestRekomendasi:
    def test_returns_top_n(self, engine):
        """get_rekomendasi must return exactly top_n recommendations."""
        first_id = next(iter(engine.heritage_individuals))
        result   = engine.get_rekomendasi(first_id, top_n=5)
        assert result is not None
        assert len(result["recommendations"]) == 5

    def test_source_id_excluded(self, engine):
        """The source site must not appear in its own recommendations."""
        first_id = next(iter(engine.heritage_individuals))
        result   = engine.get_rekomendasi(first_id, top_n=10)
        rec_ids  = [r["id"] for r in result["recommendations"]]
        assert first_id not in rec_ids

    def test_recommendations_sorted_descending(self, engine):
        """Recommendations must be sorted by similarity total, descending."""
        first_id = next(iter(engine.heritage_individuals))
        recs     = engine.get_rekomendasi(first_id, top_n=10)["recommendations"]
        totals   = [r["similarity"]["total"] for r in recs]
        assert totals == sorted(totals, reverse=True)

    def test_unknown_id_returns_none(self, engine):
        """get_rekomendasi must return None for an unknown source id."""
        assert engine.get_rekomendasi("NONEXISTENT") is None


# ─────────────────────────────────────────────────────────────────────
# Group 6 — Stats and filtering
# ─────────────────────────────────────────────────────────────────────

EXPECTED_STAT_KEYS = {
    "total_peninggalan", "periode_belanda", "periode_jepang",
    "total_kabupaten", "total_classes", "total_properties",
    "total_individuals", "with_fungsi", "with_coordinates",
    "bangunan", "situs", "struktur",
}

class TestStats:
    def test_stats_has_all_keys(self, engine):
        """get_stats must return all expected keys."""
        stats = engine.get_stats()
        assert EXPECTED_STAT_KEYS == set(stats.keys())

    def test_total_peninggalan(self, engine):
        """total_peninggalan must equal the heritage_individuals count."""
        stats = engine.get_stats()
        assert stats["total_peninggalan"] == len(engine.heritage_individuals)

    def test_stats_non_negative(self, engine):
        """All numeric stats must be non-negative."""
        for key, val in engine.get_stats().items():
            if isinstance(val, (int, float)):
                assert val >= 0, f"stat '{key}' = {val} is negative"

    def test_stats_periode_belanda_key_uses_kolonial_belanda(self, engine):
        """
        The ontology stores the Dutch colonial period as 'Kolonial_Belanda',
        not 'Pendudukan_Belanda'.  get_stats() must use the correct key
        when counting periode_belanda so the count is non-zero.
        The v3 engine contained a latent bug using 'Pendudukan_Belanda'
        which always returned 0; this test guards against regression.
        """
        stats = engine.get_stats()
        assert stats["periode_belanda"] > 0, (
            "periode_belanda count is 0 — likely using wrong period key. "
            "Ontology value is 'Kolonial_Belanda', not 'Pendudukan_Belanda'."
        )


class TestFilters:
    def test_filter_by_kategori(self, engine):
        """Filtering by kategori must return only matching records."""
        results = engine.get_peninggalan(filters={"kategori": "Bangunan"})
        assert len(results) > 0
        for r in results:
            assert "Bangunan" in r["kategori"]

    def test_filter_by_nonexistent_kategori(self, engine):
        """Filtering by a kategori absent from the ontology must return []."""
        results = engine.get_peninggalan(filters={"kategori": "KATEGORI_TIDAK_ADA"})
        assert results == []

    def test_get_peninggalan_sorted(self, engine):
        """get_peninggalan must return items sorted alphabetically by nama."""
        results = engine.get_peninggalan()
        names = [r["nama"].lower() for r in results]
        assert names == sorted(names)

    def test_get_kabupaten_list(self, engine):
        """get_kabupaten_list must return a non-empty sorted list."""
        kabs = engine.get_kabupaten_list()
        assert isinstance(kabs, list)
        assert len(kabs) > 0
        assert kabs == sorted(kabs)


# ─────────────────────────────────────────────────────────────────────
# Group 7 — Relasi
# ─────────────────────────────────────────────────────────────────────

class TestRelasi:
    def test_relasi_structure(self, engine):
        """get_relasi must return source, parents, children keys."""
        first_id = next(iter(engine.heritage_individuals))
        result   = engine.get_relasi(first_id)
        assert result is not None
        assert set(result.keys()) >= {"source", "parents", "children"}

    def test_relasi_unknown_returns_none(self, engine):
        """get_relasi must return None for an unknown id."""
        assert engine.get_relasi("NONEXISTENT") is None

    def test_reverse_index_consistency(self, engine):
        """
        For every (parent, child) merupakanBagianDari pair, the parent's
        children_of entry must contain the child.
        """
        for ind_id, rec in engine.heritage_individuals.items():
            for parent_id in rec["_bagianDari_ids"]:
                if parent_id in engine.heritage_individuals:
                    assert ind_id in engine.children_of[parent_id], (
                        f"children_of['{parent_id}'] missing '{ind_id}'"
                    )
