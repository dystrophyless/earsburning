"""Build a deterministic, allowlisted CodeBuild input. No local data or credentials."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parent
with ZipFile(root.parent / "infra/pilot/bundle.zip", "w") as archive:
    for name in ("index.html", "pilot.py", "public_app.py", "cloud.py", "Dockerfile",
                 "requirements-pilot.txt", ".dockerignore", "buildspec.yml"):
        data = (root / name).read_bytes().replace(b"\r\n", b"\n")
        info = ZipInfo(name)
        # Preserve Unix read access for the non-root container even on Windows.
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, data, compress_type=ZIP_DEFLATED)
