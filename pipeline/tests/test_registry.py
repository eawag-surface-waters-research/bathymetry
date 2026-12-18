"""Checks against the real registry and raw data."""
import filecmp

import pytest

from pipeline.build import build, validate
from pipeline.common import EU_HYDRO, RAW, load_providers, load_registry

NODE_MORPHOLOGY = RAW / "hypsometry" / "datalakes"


def test_registry_validates():
    errors, _ = validate(load_registry(), load_providers())
    assert errors == []


@pytest.mark.skipif(not EU_HYDRO.exists(), reason="EU-Hydro GeoPackage not available")
def test_build_and_legacy_identical(tmp_path):
    lakes = load_registry()
    catalogue = build(lakes, load_providers(), tmp_path)
    assert len(catalogue) == len(lakes)
    for f in NODE_MORPHOLOGY.glob("*.json"):
        assert filecmp.cmp(f, tmp_path / "legacy" / "morphology" / f.name, shallow=False), f.name
    zurich = next(l for l in catalogue if l["id"] == 5)
    assert zurich["max_depth"] == 136 and zurich["has_dem"]
