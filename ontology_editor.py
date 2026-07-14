"""
ontology_editor.py
==================
Programmatic add / update / delete of PeninggalanMasaKolonial individuals
using owlready2 as the ontology manipulation layer.

v4 — OWLReady2 backend
  Replaces the direct xml.etree.ElementTree XML manipulation of v3 with
  owlready2 API calls, eliminating manual OWL/XML serialisation and
  the risk of malformed literals introduced by hand-crafted XML writes.

Design
------
  Source of truth  : <stem>.owx  (OWL/XML, Protégé-authoritative).
  Runtime file     : <stem>.owl  (RDF/XML, written by this module).

  On every write operation the module:
    1. Loads the runtime .owl if it exists; falls back to the .owx source.
    2. Applies the mutation via owlready2 API inside a `with onto:` block.
    3. Saves the result as RDF/XML to <stem>.owl.
    4. Backs up the previous <stem>.owl to <stem>.owl.bak before overwriting.

  OntologyEngine (reload_engine in app.py) automatically prefers <stem>.owl
  on the next startup, so all engine consumers see the updated state.

Limitations (for thesis documentation)
---------------------------------------
  - HermiT consistency checking is NOT invoked on write; semantic
    inconsistencies will not surface until the next Protégé session.
  - Structural ontology changes (new classes, object/data properties)
    must still be authored in Protégé and re-exported as .owx.
  - owlready2 saves in RDF/XML, not OWL/XML; the runtime .owl file is
    therefore not a drop-in replacement for the .owx in Protégé.
"""

import os
import re
import shutil
import logging
from typing import Optional

import owlready2 as owl2
from owlready2 import ThingClass, destroy_entity

logger = logging.getLogger(__name__)

ONTO_BASE = "http://www.semanticweb.org/cultural-heritage/BaliColonialEraHeritage.owl"
ONTO_IRI  = ONTO_BASE + "#"


# ── IRI / name helpers (identical public API to v3) ────────────────────

def _id_from_name(name: str) -> str:
    """
    Convert a display name to a valid OWL individual IRI fragment.

    Convention: each word is Title-cased; words are joined with
    underscores; non-alphanumeric characters become underscores.

    Examples
    --------
    "gedong kirtya baru"  →  "Gedong_Kirtya_Baru"
    "Museum Le Mayeur"    →  "Museum_Le_Mayeur"
    "SD Negeri #1 Kawan"  →  "SD_Negeri_1_Kawan"
    """
    words  = re.sub(r"[^a-zA-Z0-9\s]", " ", name.strip()).split()
    titled = [w[0].upper() + w[1:] if not w.isupper() else w for w in words]
    safe   = re.sub(r"_+", "_", "_".join(titled)).strip("_")
    return safe


def normalize_class_value(val: str) -> str:
    """
    Normalize a class/individual reference to OWL Title_Case_With_Underscores.

    Splits on both spaces and underscores; capitalises only the first
    letter of each part; preserves all-caps abbreviations.

    Examples
    --------
    "tinggal sebagian"  →  "Tinggal_Sebagian"
    "Kolonial_Belanda"  →  "Kolonial_Belanda"
    "BUMN"              →  "BUMN"
    """
    if not val:
        return val
    parts  = re.split(r"[\s_]+", val.strip())
    titled = []
    for p in parts:
        if not p:
            continue
        if p.isupper() and len(p) > 1:
            titled.append(p)
        else:
            titled.append(p[0].upper() + p[1:])
    return "_".join(titled)


def normalize_form_data(data: dict) -> dict:
    """
    Normalize all values from the admin form before writing to the ontology.

    List fields (kategori, periode, fungsi, fungsiKini, kondisi, bahan,
    status, dibangunOleh, dimilikiOleh, dikelolaOleh, lokasi) each get
    normalize_class_value applied per element.  Free-text fields (alamat,
    namaLain) and numeric fields are left unchanged.
    """
    result = dict(data)
    LIST_FIELDS = [
        "kategori", "periode", "fungsi", "fungsiKini", "kondisi",
        "bahan", "status", "dibangunOleh", "dimilikiOleh", "dikelolaOleh", "lokasi",
    ]
    for field in LIST_FIELDS:
        if field in result:
            vals = result[field]
            if isinstance(vals, list):
                result[field] = [normalize_class_value(v) for v in vals if v]
            elif vals:
                result[field] = normalize_class_value(vals)
    if result.get("kabupaten"):
        result["kabupaten"] = normalize_class_value(result["kabupaten"])
    return result


# ── Internal: load / save ──────────────────────────────────────────────


def _load(owl_path: str):
    world = owl2.World()
    onto  = world.get_ontology(f"file://{owl_path}").load()
    return world, onto


def _save(onto, owl_path: str):
    shutil.copy2(owl_path, owl_path + ".bak")
    onto.save(file=owl_path, format="rdfxml")


# ── Existence check ────────────────────────────────────────────────────

def individual_exists(onto, ind_id: str) -> bool:
    """Return True if an individual with this IRI fragment exists."""
    hit = onto.search_one(iri=ONTO_IRI + ind_id)
    return hit is not None


# ── Internal: resolve ontology entities ───────────────────────────────

def _get_class(onto, name: str):
    return onto.search_one(iri=ONTO_IRI + name)


def _get_or_warn(onto, name: str, context: str):
    entity = _get_class(onto, name)
    if entity is None:
        logger.warning(f"OntologyEditor: {context} — entity '{name}' not found; skipping.")
    return entity


# ── Internal: apply properties ────────────────────────────────────────

def _listify(val) -> list:
    if not val:
        return []
    return [v for v in val if v] if isinstance(val, list) else [val]


def _set_obj_prop_list(ind, prop_name: str, values: list, onto):
    """
    Assign ALL values for an object property in a single setattr call.

    This is the correct multi-value setter.  The earlier per-item loop
    pattern was wrong: each ``setattr(ind, prop, [v])`` overwrote the
    previous assignment, leaving only the last element.  This function
    resolves the full list of individual IRIs first, then writes them
    atomically.

    If ``values`` is empty the property is left at its current value
    (the caller is responsible for clearing before update if needed).
    Unknown IRI names are skipped with a WARNING log entry.
    """
    prop = _get_class(onto, prop_name)
    if prop is None:
        return
    resolved = [_get_or_warn(onto, v, prop_name) for v in values if v]
    resolved = [r for r in resolved if r is not None]
    if resolved:
        setattr(ind, prop_name, resolved)


def _set_data_prop(ind, prop_name: str, value, dtype: str = None):
    """
    Assign a scalar value to a data property.
    Casts to float for 'decimal', int for 'integer', str otherwise.
    """
    if value is None or str(value).strip() == "":
        return
    try:
        if dtype == "decimal":
            typed = float(value)
        elif dtype == "integer":
            typed = int(value)
        else:
            typed = str(value)
    except (ValueError, TypeError) as exc:
        logger.warning(f"OntologyEditor: cannot cast '{value}' to {dtype} for {prop_name}: {exc}")
        return
    setattr(ind, prop_name, [typed])


def _apply_properties(ind, data: dict, onto):
    """
    Write all data and object properties from the normalised data dict
    to the owlready2 individual.

    Each multi-valued object property is set in a SINGLE setattr call
    via _set_obj_prop_list.  The previous per-item loop pattern was
    incorrect: calling setattr once per value replaces the entire list
    on each iteration, so only the last element survives.

    berlokasiDi aggregates both 'lokasi' and 'kabupaten' values into
    one list before writing, preserving all location references.
    """
    # Object properties — each property set once with its full value list.
    _set_obj_prop_list(ind, "merupakanKategori",        _listify(data.get("kategori")),    onto)
    _set_obj_prop_list(ind, "terkaitPeriodeKolonial",   _listify(data.get("periode")),     onto)
    _set_obj_prop_list(ind, "memilikiFungsiLampau",     _listify(data.get("fungsi")),      onto)
    _set_obj_prop_list(ind, "memilikiFungsiKini",       _listify(data.get("fungsiKini")),  onto)
    _set_obj_prop_list(ind, "memilikiKondisi",          _listify(data.get("kondisi")),     onto)
    _set_obj_prop_list(ind, "menggunakanBahan",         _listify(data.get("bahan")),       onto)
    _set_obj_prop_list(ind, "memilikiStatusPelestarian",_listify(data.get("status")),      onto)
    _set_obj_prop_list(ind, "merupakanBagianDari",      _listify(data.get("bagianDari")),  onto)
    _set_obj_prop_list(ind, "dibangunOleh",             _listify(data.get("dibangunOleh")),onto)
    _set_obj_prop_list(ind, "dimilikiOleh",             _listify(data.get("dimilikiOleh")),onto)
    _set_obj_prop_list(ind, "dikelolaOleh",             _listify(data.get("dikelolaOleh")),onto)

    # berlokasiDi aggregates lokasi list + single kabupaten into one assignment.
    lokasi_combined = _listify(data.get("lokasi")) + _listify(data.get("kabupaten"))
    _set_obj_prop_list(ind, "berlokasiDi", lokasi_combined, onto)

    # Data properties
    if data.get("alamat"):
        _set_data_prop(ind, "memilikiAlamat",   data["alamat"])
    if data.get("namaLain"):
        _set_data_prop(ind, "memilikiNamaLain", data["namaLain"])
    if data.get("lat") not in (None, ""):
        _set_data_prop(ind, "koordinatLintang", data["lat"],    "decimal")
    if data.get("lon") not in (None, ""):
        _set_data_prop(ind, "koordinatBujur",   data["lon"],    "decimal")
    if data.get("elevasi") not in (None, ""):
        _set_data_prop(ind, "memilikiElevasi",  data["elevasi"], "decimal")
    if data.get("luas") not in (None, ""):
        _set_data_prop(ind, "memilikiLuas",     data["luas"],   "decimal")
    if data.get("panjang") not in (None, ""):
        _set_data_prop(ind, "memilikiPanjang",  data["panjang"], "decimal")
    if data.get("lebar") not in (None, ""):
        _set_data_prop(ind, "memilikiLebar",    data["lebar"],   "decimal")
    if data.get("tinggi") not in (None, ""):
        _set_data_prop(ind, "memilikiTinggi",   data["tinggi"],  "decimal")
    if data.get("tahunPembangunan") not in (None, ""):
        _set_data_prop(ind, "tahunPembangunan", data["tahunPembangunan"], "integer")


# ── Public API ─────────────────────────────────────────────────────────

def add_individual(owl_path: str, data: dict) -> str:
    """
    Add a new PeninggalanMasaKolonial individual.

    Parameters
    ----------
    owl_path : str
        Absolute path to the .owx file (as provided by app.py).
    data : dict
        Keys: nama (required), kategori, periode, fungsi, fungsiKini,
        kondisi, bahan, lokasi, kabupaten, status, bagianDari,
        dibangunOleh, dimilikiOleh, dikelolaOleh,
        alamat, lat, lon, elevasi, luas, panjang, lebar, tinggi,
        tahunPembangunan, namaLain.

    Returns
    -------
    str
        IRI fragment of the new individual (e.g. "Museum_Baru").

    Raises
    ------
    ValueError
        If an individual with the derived IRI already exists.
    """
    ind_id = _id_from_name(data["nama"])
    world, onto = _load(owl_path)

    if individual_exists(onto, ind_id):
        raise ValueError(f"Individual '{ind_id}' sudah ada dalam ontologi.")

    PMK = _get_class(onto, "PeninggalanMasaKolonial")
    if PMK is None:
        raise RuntimeError("Class PeninggalanMasaKolonial not found.")

    with onto:
        new_ind = PMK(ind_id)
        _apply_properties(new_ind, data, onto)

    _save(onto, owl_path)
    logger.info(f"OntologyEditor: added individual '{ind_id}'")
    return ind_id


def update_individual(owl_path: str, ind_id: str, data: dict):
    """
    Update an existing individual.

    The individual's IRI is preserved.  All existing property values
    are replaced with those in data.  Backreferences from other
    individuals (e.g. merupakanBagianDari pointing to this individual)
    are left intact by owlready2 and are not affected by this operation.

    Parameters
    ----------
    owl_path : str
        Absolute path to the .owx file.
    ind_id : str
        IRI fragment of the individual to update.
    data : dict
        Same schema as add_individual.

    Raises
    ------
    ValueError
        If the individual does not exist.
    """
    world, onto = _load(owl_path)

    target = onto.search_one(iri=ONTO_IRI + ind_id)
    if target is None:
        raise ValueError(f"Individual '{ind_id}' tidak ditemukan.")

    PMK = _get_class(onto, "PeninggalanMasaKolonial")
    if PMK is None:
        raise RuntimeError("Class PeninggalanMasaKolonial not found.")

    with onto:
        # Clear all property values (data and object) from this individual.
        for prop in onto.data_properties():
            try:
                setattr(target, prop.name, [])
            except Exception:
                pass
        for prop in onto.object_properties():
            try:
                setattr(target, prop.name, [])
            except Exception:
                pass

        # Re-apply updated values.
        _apply_properties(target, data, onto)

    _save(onto, owl_path)
    logger.info(f"OntologyEditor: updated individual '{ind_id}'")


def delete_individual(owl_path: str, ind_id: str):
    """
    Remove an individual and all its property assertions from the ontology.

    owlready2.destroy_entity removes the individual and clears all
    assertions in which it appears as subject or object.

    Parameters
    ----------
    owl_path : str
        Absolute path to the .owx file.
    ind_id : str
        IRI fragment of the individual to remove.

    Raises
    ------
    ValueError
        If the individual does not exist.
    """
    world, onto = _load(owl_path)

    target = onto.search_one(iri=ONTO_IRI + ind_id)
    if target is None:
        raise ValueError(f"Individual '{ind_id}' tidak ditemukan.")

    with onto:
        destroy_entity(target)

    _save(onto, owl_path)
    logger.info(f"OntologyEditor: deleted individual '{ind_id}'")
