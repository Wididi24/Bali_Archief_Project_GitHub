"""
tests/test_ontology_editor.py
==============================
TDD test suite for ontology_editor.py (owlready2 backend).

Run with:
    python -m pytest tests/test_ontology_editor.py -v

Each test that mutates the ontology works against a temporary copy of
the .owx fixture so the canonical source file is never modified.
"""

import os
import sys
import shutil
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ontology_editor import (
    add_individual,
    update_individual,
    delete_individual,
    individual_exists,
    _id_from_name,
    normalize_class_value,
    normalize_form_data,
    _load,
    _runtime_path,
    ONTO_IRI,
)
from ontology_engine import OntologyEngine

# ── Fixture path ──────────────────────────────────────────────────────
OWX_SOURCE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ontology", "BaliColonialEraHeritage.owx",
)

BASELINE_COUNT = 96  # Known count of PeninggalanMasaKolonial in the fixture


@pytest.fixture
def owx_copy():
    """
    Create a temporary copy of the .owx fixture in a temp directory.
    Yields the copy's path; cleans up the temp directory on teardown.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        dst = os.path.join(tmpdir, "BaliColonialEraHeritage.owx")
        shutil.copy2(OWX_SOURCE, dst)
        yield dst


def _count_heritage(owl_path: str) -> int:
    """Reload OntologyEngine from owl_path and return heritage individual count."""
    return len(OntologyEngine(owl_path).heritage_individuals)


# ─────────────────────────────────────────────────────────────────────
# Group 1 — Name / IRI normalisation helpers
# ─────────────────────────────────────────────────────────────────────

class TestIdFromName:
    def test_simple_lowercase(self):
        assert _id_from_name("gedong kirtya baru") == "Gedong_Kirtya_Baru"

    def test_mixed_case(self):
        assert _id_from_name("Museum Le Mayeur") == "Museum_Le_Mayeur"

    def test_special_characters_stripped(self):
        assert _id_from_name("SD Negeri #1 Kawan") == "SD_Negeri_1_Kawan"

    def test_extra_whitespace(self):
        result = _id_from_name("  Puri  Agung  ")
        assert result == "Puri_Agung"

    def test_all_caps_preserved(self):
        result = _id_from_name("BUMN Bali")
        assert result == "BUMN_Bali"


class TestNormalizeClassValue:
    def test_simple_space(self):
        assert normalize_class_value("tinggal sebagian") == "Tinggal_Sebagian"

    def test_compound_underscore_preserved(self):
        """Kolonial_Belanda must not be downcased to Kolonial_belanda."""
        assert normalize_class_value("Kolonial_Belanda") == "Kolonial_Belanda"

    def test_already_correct(self):
        assert normalize_class_value("Tinggal_Sebagian") == "Tinggal_Sebagian"

    def test_all_caps_abbreviation(self):
        assert normalize_class_value("BUMN") == "BUMN"

    def test_empty_string(self):
        assert normalize_class_value("") == ""

    def test_none_passthrough(self):
        assert normalize_class_value(None) is None


class TestNormalizeFormData:
    def test_list_field_normalised(self):
        data = {"kategori": ["bangunan"], "nama": "Test Site"}
        result = normalize_form_data(data)
        assert result["kategori"] == ["Bangunan"]

    def test_nama_untouched(self):
        data = {"nama": "Museum Le Mayeur"}
        result = normalize_form_data(data)
        assert result["nama"] == "Museum Le Mayeur"

    def test_kabupaten_normalised(self):
        data = {"kabupaten": "gianyar"}
        result = normalize_form_data(data)
        assert result["kabupaten"] == "Gianyar"

    def test_empty_values_excluded(self):
        data = {"kategori": ["Bangunan", "", None]}
        result = normalize_form_data(data)
        assert "" not in result["kategori"]
        assert None not in result["kategori"]


# ─────────────────────────────────────────────────────────────────────
# Group 2 — individual_exists
# ─────────────────────────────────────────────────────────────────────

class TestIndividualExists:
    def test_existing_individual(self, owx_copy):
        _, onto = _load(owx_copy)
        assert individual_exists(onto, "Batalyon_Zeni_Tempur_18") is True

    def test_nonexistent_individual(self, owx_copy):
        _, onto = _load(owx_copy)
        assert individual_exists(onto, "GHOST_INDIVIDUAL_999") is False


# ─────────────────────────────────────────────────────────────────────
# Group 3 — add_individual
# ─────────────────────────────────────────────────────────────────────

MINIMAL_DATA = {
    "nama":     "Museum Test OWLReady2",
    "kategori": ["Bangunan"],
    "periode":  ["Kolonial_Belanda"],
    "kondisi":  ["Utuh"],
}

FULL_DATA = {
    "nama":             "Gedung Test Lengkap",
    "kategori":         ["Bangunan"],
    "periode":          ["Kolonial_Belanda"],
    "kondisi":          ["Utuh"],
    "bahan":            ["Batu", "Bata"],
    "lokasi":           ["Denpasar_Selatan"],
    "kabupaten":        "Kota_Denpasar",
    "fungsi":           ["Administrasi"],
    "alamat":           "Jalan Test No. 42",
    "lat":              "-8.670",
    "lon":              "115.212",
    "tahunPembangunan": "1930",
    "namaLain":         "Kantor Test",
}


class TestAddIndividual:
    def test_add_minimal_increments_count(self, owx_copy):
        """Adding a minimal individual must increase heritage count by 1."""
        add_individual(owx_copy, MINIMAL_DATA)
        assert _count_heritage(owx_copy) == BASELINE_COUNT + 1

    def test_add_returns_correct_id(self, owx_copy):
        ind_id = add_individual(owx_copy, MINIMAL_DATA)
        assert ind_id == "Museum_Test_OWLReady2"

    def test_add_full_individual_increments_count(self, owx_copy):
        add_individual(owx_copy, FULL_DATA)
        assert _count_heritage(owx_copy) == BASELINE_COUNT + 1

    def test_add_duplicate_raises(self, owx_copy):
        """Adding an individual whose IRI already exists must raise ValueError."""
        add_individual(owx_copy, MINIMAL_DATA)
        with pytest.raises(ValueError, match="sudah ada"):
            add_individual(owx_copy, MINIMAL_DATA)

    def test_add_preserves_existing_count(self, owx_copy):
        """After add, all pre-existing individuals must still be present."""
        add_individual(owx_copy, MINIMAL_DATA)
        count = _count_heritage(owx_copy)
        assert count == BASELINE_COUNT + 1

    def test_add_persists_kategori(self, owx_copy):
        """Kategori must be readable via OntologyEngine after add."""
        add_individual(owx_copy, MINIMAL_DATA)
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Museum_Test_OWLReady2")
        assert rec is not None
        assert "Bangunan" in rec["kategori"]

    def test_add_persists_data_properties(self, owx_copy):
        """Alamat, lat, lon must survive the add-save-reload cycle."""
        add_individual(owx_copy, FULL_DATA)
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Gedung_Test_Lengkap")
        assert rec is not None
        assert rec["alamat"] == "Jalan Test No. 42"
        assert rec["lat"] is not None
        assert abs(float(rec["lat"]) - (-8.670)) < 1e-3

    def test_add_persists_tahun_pembangunan(self, owx_copy):
        """tahunPembangunan (integer) must survive the round-trip."""
        add_individual(owx_copy, FULL_DATA)
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Gedung_Test_Lengkap")
        assert rec["tahunPembangunan"] is not None

    def test_add_persists_multi_value_bahan(self, owx_copy):
        """
        All bahan values must survive the round-trip when multiple materials
        are specified.  This is a regression test for the per-item setattr
        bug where each loop iteration overwrote the previous value, leaving
        only the last element.
        """
        add_individual(owx_copy, {
            **MINIMAL_DATA,
            "bahan": ["Batu", "Bata", "Kayu"],
        })
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Museum_Test_OWLReady2")
        assert rec is not None
        stored = set(rec["bahan"])
        assert stored == {"Batu", "Bata", "Kayu"}, \
            f"Expected all 3 bahan values, got: {stored}"

    def test_add_persists_multi_value_fungsi(self, owx_copy):
        """
        Multiple fungsi values must all be persisted correctly.
        """
        add_individual(owx_copy, {
            **MINIMAL_DATA,
            "fungsi": ["Kantor", "Pengadilan"],
        })
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Museum_Test_OWLReady2")
        stored = set(rec["fungsi"])
        assert stored == {"Kantor", "Pengadilan"}, \
            f"Expected both fungsi values, got: {stored}"

    def test_add_creates_runtime_owl_file(self, owx_copy):
        """add_individual must create a .owl file alongside the .owx."""
        runtime = owx_copy.replace(".owx", ".owl")
        assert not os.path.exists(runtime), "runtime file should not exist before add"
        add_individual(owx_copy, MINIMAL_DATA)
        assert os.path.exists(runtime), "runtime .owl file must be created after add"


# ─────────────────────────────────────────────────────────────────────
# Group 4 — update_individual
# ─────────────────────────────────────────────────────────────────────

class TestUpdateIndividual:
    def test_update_does_not_change_count(self, owx_copy):
        """update_individual must not change the total heritage count."""
        add_individual(owx_copy, MINIMAL_DATA)
        before = _count_heritage(owx_copy)
        update_individual(owx_copy, "Museum_Test_OWLReady2", {
            **MINIMAL_DATA, "kondisi": ["Rusak_Sebagian"],
        })
        after = _count_heritage(owx_copy)
        assert before == after

    def test_update_changes_kondisi(self, owx_copy):
        """Updated kondisi must be reflected in a fresh OntologyEngine."""
        add_individual(owx_copy, MINIMAL_DATA)
        # Use Tinggal_Sebagian (valid KondisiPeninggalan individual in ontology).
        # Rusak_Sebagian does not exist in this ontology; valid values are
        # Utuh, Tinggal_Sebagian, Musnah.
        update_individual(owx_copy, "Museum_Test_OWLReady2", {
            **MINIMAL_DATA, "kondisi": ["Tinggal_Sebagian"],
        })
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Museum_Test_OWLReady2")
        assert "Tinggal_Sebagian" in rec["kondisi"]

    def test_update_changes_alamat(self, owx_copy):
        """Updated alamat must replace the old value."""
        add_individual(owx_copy, FULL_DATA)
        new_data = {**FULL_DATA, "alamat": "Jalan Baru No. 99"}
        update_individual(owx_copy, "Gedung_Test_Lengkap", new_data)
        eng = OntologyEngine(owx_copy)
        rec = eng.get_peninggalan_by_id("Gedung_Test_Lengkap")
        assert rec["alamat"] == "Jalan Baru No. 99"

    def test_update_nonexistent_raises(self, owx_copy):
        """Updating an individual that does not exist must raise ValueError."""
        with pytest.raises(ValueError, match="tidak ditemukan"):
            update_individual(owx_copy, "GHOST_INDIVIDUAL_999", MINIMAL_DATA)


# ─────────────────────────────────────────────────────────────────────
# Group 5 — delete_individual
# ─────────────────────────────────────────────────────────────────────

class TestDeleteIndividual:
    def test_delete_decrements_count(self, owx_copy):
        """delete_individual must reduce heritage count by 1."""
        add_individual(owx_copy, MINIMAL_DATA)
        before = _count_heritage(owx_copy)
        delete_individual(owx_copy, "Museum_Test_OWLReady2")
        after = _count_heritage(owx_copy)
        assert after == before - 1

    def test_delete_removes_from_engine(self, owx_copy):
        """Deleted individual must not be retrievable via OntologyEngine."""
        add_individual(owx_copy, MINIMAL_DATA)
        delete_individual(owx_copy, "Museum_Test_OWLReady2")
        eng = OntologyEngine(owx_copy)
        assert eng.get_peninggalan_by_id("Museum_Test_OWLReady2") is None

    def test_delete_restores_original_count(self, owx_copy):
        """After add-then-delete, count must equal the baseline."""
        add_individual(owx_copy, MINIMAL_DATA)
        delete_individual(owx_copy, "Museum_Test_OWLReady2")
        assert _count_heritage(owx_copy) == BASELINE_COUNT

    def test_delete_nonexistent_raises(self, owx_copy):
        """Deleting a non-existent individual must raise ValueError."""
        with pytest.raises(ValueError, match="tidak ditemukan"):
            delete_individual(owx_copy, "GHOST_INDIVIDUAL_999")

    def test_delete_preserves_unrelated_individuals(self, owx_copy):
        """All other individuals must be intact after a delete."""
        add_individual(owx_copy, MINIMAL_DATA)
        eng_before = OntologyEngine(owx_copy)
        other_ids  = set(eng_before.heritage_individuals) - {"Museum_Test_OWLReady2"}

        delete_individual(owx_copy, "Museum_Test_OWLReady2")
        eng_after = OntologyEngine(owx_copy)

        for oid in other_ids:
            assert oid in eng_after.heritage_individuals, \
                f"Individual '{oid}' was incorrectly removed during delete"


# ─────────────────────────────────────────────────────────────────────
# Group 6 — Runtime file management
# ─────────────────────────────────────────────────────────────────────

class TestRuntimeFile:
    def test_runtime_path_derivation(self):
        assert _runtime_path("/path/to/onto.owx") == "/path/to/onto.owl"

    def test_backup_created_on_second_write(self, owx_copy):
        """A .owl.bak file must exist after the second write operation."""
        runtime = owx_copy.replace(".owx", ".owl")
        bak     = runtime + ".bak"
        add_individual(owx_copy, MINIMAL_DATA)
        assert not os.path.exists(bak), "backup must not exist after first write"
        delete_individual(owx_copy, "Museum_Test_OWLReady2")
        assert os.path.exists(bak), "backup must exist after second write"

    def test_source_owx_unmodified(self, owx_copy):
        """add_individual must not modify the source .owx file."""
        mtime_before = os.path.getmtime(owx_copy)
        add_individual(owx_copy, MINIMAL_DATA)
        mtime_after = os.path.getmtime(owx_copy)
        assert mtime_before == mtime_after, \
            "Source .owx file was modified; only the runtime .owl should be written."

    def test_engine_loads_runtime_after_edit(self, owx_copy):
        """
        After an edit, OntologyEngine must load the runtime .owl (not the
        original .owx) and reflect the mutation.
        """
        add_individual(owx_copy, MINIMAL_DATA)
        eng = OntologyEngine(owx_copy)
        assert eng.get_peninggalan_by_id("Museum_Test_OWLReady2") is not None
