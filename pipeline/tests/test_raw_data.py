"""Behaviour when the EU-Hydro GeoPackage is missing, and making it from the basin files."""
import sys

import geopandas as gpd
import pyogrio
import pytest
from shapely.geometry import box

from pipeline import build, eu_hydro
from pipeline.common import EU_HYDRO_LAYER


def test_build_without_eu_hydro_keeps_existing_output(tmp_path, monkeypatch):
    (tmp_path / "catalogue.json").write_text("{}")
    monkeypatch.setattr(build, "EU_HYDRO", tmp_path / "missing.gpkg")
    monkeypatch.setattr(sys, "argv", ["build", "--out", str(tmp_path)])
    with pytest.raises(SystemExit) as e:
        build.main()
    assert "land.copernicus.eu" in str(e.value)
    assert (tmp_path / "catalogue.json").read_text() == "{}"


def write_basin(folder, basin, i):
    df = gpd.GeoDataFrame({"OBJECT_ID": [f"IW{i}"], "NAM": [basin], "REX": ["CH"], "ALTITUDE": [400.0],
                           "AREA_GEO": [1.0]}, geometry=[box(i, 0, i + 1, 1)], crs="EPSG:3035")
    (folder / basin).mkdir()
    pyogrio.write_dataframe(df, folder / basin / f"euhydro_{basin}_v013.gpkg", layer=eu_hydro.SOURCE_LAYER)


def test_merge_basins(tmp_path):
    for i, basin in enumerate(eu_hydro.BASINS):
        write_basin(tmp_path, basin, i)
    out = tmp_path / "out" / "merged.gpkg"
    eu_hydro.merge(tmp_path, out)
    df = pyogrio.read_dataframe(out, layer=EU_HYDRO_LAYER)
    assert sorted(df["OBJECT_ID"]) == ["IW0", "IW1", "IW2", "IW3", "IW4"]
    assert list(out.parent.iterdir()) == [out]


def test_merge_names_missing_basins(tmp_path):
    write_basin(tmp_path, "rhine", 0)
    with pytest.raises(SystemExit, match="danube, po, rhone, seine"):
        eu_hydro.merge(tmp_path, tmp_path / "merged.gpkg")
