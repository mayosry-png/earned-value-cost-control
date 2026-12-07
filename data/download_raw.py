"""Download the eight source workbooks of the Thiele/Ryan/Abbasi project portfolio.

The data are published on Figshare under CC BY 4.0:

    Thiele, B., Ryan, M., Abbasi, A. (2020). Project Portfolio Dataset.
    figshare. https://doi.org/10.6084/m9.figshare.12998822.v3

and described in:

    Thiele, B., Ryan, M., Abbasi, A. (2020). Developing a dataset of real projects
    for portfolio, program and project control management research.
    Data in Brief 34:106659. https://doi.org/10.1016/j.dib.2020.106659

Every file is verified against the SHA-256 recorded in MANIFEST below, so a changed
or corrupted download stops the pipeline instead of silently changing the results.

Usage:  python data/download_raw.py
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"
BASE = "https://ndownloader.figshare.com/files/"

# (project_id, figshare file id, file name, sha256 of the file this project uses)
MANIFEST = [
    ("P01", 24779921, "P018 - P01 Airport Carpark.xlsx",
     "5024c28fd117079804617de34a9663a23cffd941d1fc7852a137fbd51e601313"),
    ("P02", 24779912, "P019 - P02 Landfill Cell.xlsx",
     "964e18cc6c986ca9b1deda4a24c87eccc2d25ba39d36283bf052d83fa79d5fe1"),
    ("P03", 24779915, "P020 - P03 Regional Bypass Road.xlsx",
     "e701f147bb30935717df3e2338566810435d61c7bc6d9942b6844893ba6c3cbc"),
    ("P04", 24779909, "P021 - P04 Regional Arterial Pavement Repairs.xlsx",
     "17db47d145fd2fa16374e0eb1a856493af59a3b44dc0b4ea5edabc0465c57bc4"),
    ("P05", 24779918, "P022 - P05 Semi-Urban Road Reconstruction.xlsx",
     "0ceeb8c394b3c971dca047538b6683fe57ac907499ea8fad5fae2c8f38335b78"),
    ("P06", 24779927, "P024 - P06 Urban Road Reconstruction.xlsx",
     "6f6b763a4e3607200996f82e8d417b80cbace1923d353370bf86ce4561b60f02"),
    ("P17", 24779930, "P038 - P17 Marina Sub-division.xlsx",
     "b9dff44e73b87318815581822e50baeb42932486260008184778377418cc48b9"),
    ("P18", 24779933, "P039 - P18 Rural Road Repairs.xlsx",
     "af2eafd24cf7989372cb1522c30a980621e9f4b90ce5f3e9adcb9c679f03aeaf"),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(project_id: str, file_id: int, name: str, digest: str) -> None:
    target = RAW / name
    if target.exists() and sha256(target) == digest:
        print(f"{project_id}: {name} already present, checksum ok")
        return
    RAW.mkdir(parents=True, exist_ok=True)
    url = f"{BASE}{file_id}"
    print(f"{project_id}: downloading {url}")
    with urllib.request.urlopen(url, timeout=180) as response:
        payload = response.read()
    target.write_bytes(payload)
    got = sha256(target)
    if got != digest:
        target.unlink()
        raise SystemExit(f"{project_id}: checksum mismatch for {name}\n  expected {digest}\n  got      {got}")
    print(f"{project_id}: saved {name} ({len(payload):,} bytes)")


def main() -> int:
    for project_id, file_id, name, digest in MANIFEST:
        fetch(project_id, file_id, name, digest)
    print("\nAll eight workbooks present and verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
