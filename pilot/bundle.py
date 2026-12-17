"""Build a deterministic, allowlisted CodeBuild input. No local data or credentials."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parent
with ZipFile(root.parent / "infra/pilot/bundle.zip", "w") as archive:
    for name in ("index.html", "pilot.py", "public_app.py", "cloud.py", "Dockerfile",
                 "requirements-pilot.txt", ".dockerignore", "buildspec.yml"):
        data = (root / name).read_bytes().replace(b"\r\n", b"\n")
        archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
