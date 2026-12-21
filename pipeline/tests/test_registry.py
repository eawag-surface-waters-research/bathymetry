"""Checks against the real registry and raw data."""
import json

import pytest
from shapely import STRtree

from pipeline import outlines
from pipeline.build import build, validate
from pipeline.common import EU_HYDRO, RAW, load_providers, load_registry
from pipeline.hypsometry import normalise, read_datalakes

NODE_MORPHOLOGY = RAW / "hypsometry" / "datalakes"


def test_registry_validates():
    errors, _ = validate(load_registry(), load_providers())
    assert errors == []


def test_depth_and_area_match_datalakes():
    """Applications rely on these: the build may convert volume, but never depth or area."""
    files = sorted(NODE_MORPHOLOGY.glob("*.json"))
    assert files
    for f in files:
        source = json.loads(f.read_text(encoding="utf-8"))
        curve = normalise(read_datalakes(f))
        assert curve["area"] == [float(v) for v in source["Area"]["values"]], f.name
        depth = [float(v) for v in source["Depth"]["values"]]
        assert curve["depth"] == pytest.approx(depth, rel=0, abs=1e-9), f.name  # rounding only drops float noise


@pytest.mark.skipif(not EU_HYDRO.exists(), reason="EU-Hydro GeoPackage not available")
def test_build_real_registry(tmp_path):
    lakes = load_registry()
    catalogue = build(lakes, load_providers(), tmp_path)
    assert len(catalogue) == len(lakes)
    assert not (tmp_path / "legacy").exists()
    zurich = next(l for l in catalogue if l["id"] == 5)
    assert zurich["max_depth"] == 136 and zurich["has_dem"]


@pytest.mark.skipif(not EU_HYDRO.exists(), reason="EU-Hydro GeoPackage not available")
def test_outlines_do_not_overlap():
    """An EU-Hydro polygon can cover two of our lakes: cut one out with `subtract`."""
    lakes = [l for l in load_registry() if l.get("outline")]
    by_id, cache = {l["id"]: l for l in lakes}, outlines.eu_cache_for(lakes)
    geoms = [outlines.to_laea(outlines.load_outline(l, cache, by_id)) for l in lakes]
    left, right = STRtree(geoms).query(geoms, predicate="intersects")
    overlaps = [(lakes[a]["name"], lakes[b]["name"]) for a, b in zip(left, right)
                if a < b and geoms[a].intersection(geoms[b]).area > 1_000]
    assert overlaps == []
