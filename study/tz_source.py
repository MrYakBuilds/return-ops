"""Collect two representations of the same historical IANA releases on Linux."""

import hashlib
import io
import json
import subprocess
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

EDITIONS = {
    "2022a": "2022.1",
    "2022g": "2022.7",
    "2023a": "2023.1",
    "2023b": "2023.2",
    "2023c": "2023.3",
    "2023d": "2023.4",
    "2024a": "2024.1",
    "2024b": "2024.2",
    "2025a": "2025.1",
    "2025b": "2025.2",
}
PLACES = (
    "Asia/Beirut",
    "Asia/Almaty",
    "America/Asuncion",
    "Africa/Cairo",
    "America/Mexico_City",
    "Asia/Amman",
    "Asia/Damascus",
    "Asia/Gaza",
    "America/Nuuk",
    "America/Ojinaga",
    "America/Scoresbysund",
    "America/Santiago",
    "Asia/Tehran",
    "America/New_York",
    "Asia/Shanghai",
    "Europe/London",
    "Asia/Tokyo",
    "America/Los_Angeles",
)
REGIONS = (
    "africa antarctica asia australasia europe northamerica southamerica etcetera backward".split()
)


def download(url):
    for n in range(3):
        try:
            with urlopen(url, timeout=35) as r:
                return r.read()
        except OSError:
            if n == 2:
                raise
            time.sleep(2**n)


def sources():
    primary = {}
    reference = {}
    manifest = {}
    for edition, build in EDITIONS.items():
        source = f"https://data.iana.org/time-zones/releases/tzdata{edition}.tar.gz"
        raw = download(source)
        with (
            tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as arc,
            tempfile.TemporaryDirectory() as td,
        ):
            root = Path(td)
            assert arc.extractfile("version").read().decode().strip() == edition
            for region in REGIONS:
                (root / region).write_bytes(arc.extractfile(region).read())
            subprocess.run(["zic", "-d", "compiled", *REGIONS], cwd=td, check=True, capture_output=True)
            primary[edition] = {
                z: ZoneInfo.from_file(io.BytesIO((root / "compiled" / z).read_bytes())) for z in PLACES
            }
        metadata = json.loads(download("https://pypi.org/pypi/tzdata/" + build + "/json"))
        wheel = next(f for f in metadata["urls"] if f["filename"].endswith(".whl"))
        binary = download(wheel["url"])
        assert hashlib.sha256(binary).hexdigest() == wheel["digests"]["sha256"]
        with zipfile.ZipFile(io.BytesIO(binary)) as package:
            assert edition in package.read("tzdata/__init__.py").decode()
            reference[edition] = {
                z: ZoneInfo.from_file(io.BytesIO(package.read("tzdata/zoneinfo/" + z))) for z in PLACES
            }
        manifest[edition] = dict(
            source=source,
            sha256=hashlib.sha256(raw).hexdigest(),
            build=build,
            wheel=wheel["digests"]["sha256"],
        )
        print(edition, len(primary[edition]), flush=True)
    return primary, reference, manifest
