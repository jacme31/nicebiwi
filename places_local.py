"""Offline place names from an OpenStreetMap extract (Geofabrik), filtered with osmium.

Build once (or to refresh):  python places_local.py [data_dir] [--add] [pbf_url ...]
The result is a compact TSV file (kind, lat, lon, name) searched with numpy.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

import numpy as np
import requests

DEFAULT_PBF_URL = "https://download.geofabrik.de/europe/france-latest.osm.pbf"
PLACES_FILENAME = "places.tsv"
SOURCES_FILENAME = "sources.json"
OSM_FILTERS = [
    "n/place=city,town,village,hamlet,locality,isolated_dwelling",
    "n/mountain_pass=yes",
    "n/natural=saddle,peak",
]
KIND_PLACE, KIND_PASS, KIND_PEAK = 0, 1, 2
# A pass lies on the road; a peak is rarely reachable by bike, so it only counts when the climb ends right on it.
PASS_RADIUS_M = 1500.0
PEAK_RADIUS_M = 250.0
_KIND_NAMES = {"place": KIND_PLACE, "pass": KIND_PASS, "peak": KIND_PEAK}

ProgressFn = Callable[[str], None]


def find_osmium() -> str | None:
    found = shutil.which("osmium")
    if found:
        return found
    candidate = Path(sys.executable).parent / "osmium"
    return str(candidate) if candidate.exists() else None


def _download(url: str, target: Path, progress: ProgressFn) -> None:
    part = target.with_suffix(target.suffix + ".part")
    with requests.get(url, stream=True, timeout=60, headers={"User-Agent": "biwipy-proto/1.0"}) as response:
        response.raise_for_status()
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        last_pct = -1
        with part.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1 << 20):
                file.write(chunk)
                done += len(chunk)
                pct = int(done * 100 / total) if total else -1
                if pct != last_pct:
                    last_pct = pct
                    size_txt = f"{done / 1e6:.0f}/{total / 1e6:.0f} MB" if total else f"{done / 1e6:.0f} MB"
                    progress(f"Download: {size_txt}" + (f" ({pct} %)" if total else ""))
    part.replace(target)


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:3])} failed: {result.stderr.strip() or result.stdout.strip()}")


def parse_urls(value: str | list[str] | None) -> list[str]:
    """Accept a list or a text with one URL per line (or separated by spaces/commas)."""
    if value is None:
        return []
    if isinstance(value, str):
        value = value.replace(",", "\n").split()
    return [u.strip() for u in value if u and u.strip()]


def _feature_lines(seq: Path):
    with seq.open("r", encoding="utf-8") as src:
        for line in src:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            try:
                feature = json.loads(line)
                props = feature.get("properties") or {}
                name = str(props.get("name") or "").replace("\t", " ").strip()
                lon, lat = feature["geometry"]["coordinates"][:2]
            except Exception:
                continue
            if not name:
                continue
            if props.get("mountain_pass") == "yes" or props.get("natural") == "saddle":
                kind = "pass"
            elif props.get("natural") == "peak":
                kind = "peak"
            elif props.get("place"):
                kind = "place"
            else:
                continue
            yield f"{kind}\t{lat:.6f}\t{lon:.6f}\t{name}\n"


def build_local_places(
    data_dir: str | Path,
    pbf_urls: str | list[str] | None = None,
    progress: ProgressFn = print,
    keep_pbf: bool = False,
    append: bool = False,
) -> Path:
    """Download each OSM extract, keep named places/passes/peaks and merge them into one places.tsv.

    With append=True the existing places.tsv is kept and only URLs not yet listed in
    sources.json are downloaded and merged.
    """
    requested = parse_urls(pbf_urls) or [DEFAULT_PBF_URL]
    osmium = find_osmium()
    if osmium is None:
        raise RuntimeError("osmium executable not found (install it in the active conda environment)")

    out_dir = Path(data_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    pbf = out_dir / "source.osm.pbf"
    filtered = out_dir / "filtered.osm.pbf"
    seq = out_dir / "filtered.geojsonseq"
    tsv = out_dir / PLACES_FILENAME
    tmp = tsv.with_suffix(".tmp")
    sources_path = out_dir / SOURCES_FILENAME

    known: list[str] = []
    if append and sources_path.exists():
        try:
            known = [str(u) for u in json.loads(sources_path.read_text(encoding="utf-8"))]
        except Exception:
            known = []
    keep_existing = append and tsv.exists()
    urls = [u for u in requested if u not in known] if keep_existing else requested
    if keep_existing and not urls:
        progress("Nothing to add: all URLs are already in the database.")
        return tsv

    seen: set[str] = set()  # exact duplicate lines (features on region borders)
    try:
        with tmp.open("w", encoding="utf-8") as dst:
            if keep_existing:
                with tsv.open("r", encoding="utf-8") as existing:
                    for row in existing:
                        if row not in seen:
                            seen.add(row)
                            dst.write(row)
            for number, url in enumerate(urls, start=1):
                prefix = f"[{number}/{len(urls)}] "
                _download(url, pbf, lambda m, p=prefix: progress(p + m))
                progress(prefix + "Filtering places (osmium tags-filter)...")
                _run([osmium, "tags-filter", "--overwrite", "-o", str(filtered), str(pbf), *OSM_FILTERS])
                progress(prefix + "Exporting (osmium export)...")
                _run([osmium, "export", "--overwrite", "-f", "geojsonseq", "-o", str(seq), str(filtered)])
                progress(prefix + "Writing index...")
                for row in _feature_lines(seq):
                    if row not in seen:
                        seen.add(row)
                        dst.write(row)
                if not keep_pbf:
                    pbf.unlink(missing_ok=True)
        tmp.replace(tsv)
        integrated = known + [u for u in urls if u not in known] if keep_existing else list(urls)
        sources_path.write_text(json.dumps(integrated, indent=2), encoding="utf-8")
    finally:
        for path in (filtered, seq, pbf.with_suffix(pbf.suffix + ".part")):
            path.unlink(missing_ok=True)
        if not keep_pbf:
            pbf.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)

    _indexes.pop(str(out_dir), None)
    progress(f"Done: {len(seen)} named places in {tsv}")
    return tsv


class LocalPlaces:
    def __init__(self, tsv: Path):
        kinds: list[int] = []
        lats: list[float] = []
        lons: list[float] = []
        names: list[str] = []
        with tsv.open("r", encoding="utf-8") as file:
            for line in file:
                parts = line.rstrip("\n").split("\t", 3)
                if len(parts) != 4 or parts[0] not in _KIND_NAMES:
                    continue
                kinds.append(_KIND_NAMES[parts[0]])
                lats.append(float(parts[1]))
                lons.append(float(parts[2]))
                names.append(parts[3])
        self.kinds = np.asarray(kinds, dtype=np.int8)
        self.lats = np.asarray(lats, dtype=np.float64)
        self.lons = np.asarray(lons, dtype=np.float64)
        self.names = names

    def nearest(self, lat: float, lon: float, kind: int, max_m: float) -> str:
        if not len(self.names):
            return ""
        # Cheap bounding-box prefilter, then equirectangular distance
        dlat = max_m / 111320.0
        mask = (self.kinds == kind) & (np.abs(self.lats - lat) <= dlat)
        idx = np.nonzero(mask)[0]
        if not len(idx):
            return ""
        dy = np.radians(self.lats[idx] - lat) * 6371000.0
        dx = np.radians(self.lons[idx] - lon) * np.cos(np.radians(lat)) * 6371000.0
        dist = np.hypot(dx, dy)
        best = int(np.argmin(dist))
        return self.names[int(idx[best])] if dist[best] <= max_m else ""

    def lookup(
        self,
        lat: float,
        lon: float,
        pass_radius_m: float = PASS_RADIUS_M,
        peak_radius_m: float = PEAK_RADIUS_M,
        place_radius_m: float = 10000.0,
    ) -> str:
        feature = self.nearest(lat, lon, KIND_PASS, pass_radius_m) or self.nearest(lat, lon, KIND_PEAK, peak_radius_m)
        commune = self.nearest(lat, lon, KIND_PLACE, place_radius_m)
        if feature and commune and feature != commune:
            return f"{feature} ({commune})"
        return feature or commune


_indexes: dict[str, LocalPlaces | None] = {}
_index_lock = threading.Lock()


def get_index(data_dir: str | Path | None) -> LocalPlaces | None:
    """Return the loaded index for data_dir, or None when no local data is available."""
    if not data_dir:
        return None
    key = str(Path(data_dir).expanduser())
    with _index_lock:
        if key not in _indexes:
            tsv = Path(key) / PLACES_FILENAME
            try:
                _indexes[key] = LocalPlaces(tsv) if tsv.exists() else None
            except Exception:
                _indexes[key] = None
        return _indexes[key]


def has_local_data(data_dir: str | Path | None) -> bool:
    return bool(data_dir) and (Path(data_dir).expanduser() / PLACES_FILENAME).exists()


if __name__ == "__main__":
    target_dir = sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / ".config" / "biwipy" / "places")
    args = sys.argv[2:]
    add_mode = "--add" in args
    build_local_places(target_dir, [a for a in args if a != "--add"] or None, append=add_mode, progress=lambda m: print(m, flush=True))
