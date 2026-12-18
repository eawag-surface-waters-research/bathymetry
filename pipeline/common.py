"""Shared paths and helpers for the bathymetry pipeline."""
import json
import os
import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "registry"
LAKES_DIR = REGISTRY / "lakes"
RAW = ROOT / "raw"
OUT = Path(os.environ.get("BATHY_OUT", ROOT / "public" / "data"))  # served by Amplify at /data
EU_HYDRO = Path(os.environ.get("BATHY_EU_HYDRO", RAW / "eu_hydro" / "europe_surface_water.gpkg"))
EU_HYDRO_LAYER = "europe"

_TRANSLIT = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "æ": "ae", "ø": "o", "å": "a"}


def ascii_fold(text):
    """Lower-case ASCII form of a name, with German umlauts transliterated (Zürich -> zuerich)."""
    text = text.lower()
    for k, v in _TRANSLIT.items():
        text = text.replace(k, v)
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", ascii_fold(text)).strip("-")


def lake_file(lake):
    return LAKES_DIR / f"{lake['id']}-{lake['slug']}.yml"


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def dump_yaml(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, width=100)


def load_registry():
    """All lake entries, sorted by id."""
    lakes = [load_yaml(p) for p in sorted(LAKES_DIR.glob("*.yml"))]
    return sorted(lakes, key=lambda l: l["id"])


def load_providers():
    return load_yaml(REGISTRY / "providers.yml") or {}


def write_json(data, path, compact=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if compact:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, f, ensure_ascii=False, indent=2)
