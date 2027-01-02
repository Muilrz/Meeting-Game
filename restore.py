"""Reassemble the original ZIP from the six binary parts. Python 3.8+, offline."""
import hashlib
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO

root = Path(__file__).resolve().parent
name = "MeetingGame_Submission_1229.zip"
expected = "45bea3eabb76c9491a9a9f4db545d2536d0807a6b852da1fa3f708ed076fa920"
out = root / name
if out.exists():
    data = out.read_bytes()
else:
    data = b"".join((root / "parts" / (name + f".{n:03}")).read_bytes() for n in range(1, 7))
if len(data) != 17572141 or hashlib.sha256(data).hexdigest() != expected:
    raise SystemExit("Size or SHA-256 mismatch. No file was written.")
with ZipFile(BytesIO(data)) as archive:
    files = [entry for entry in archive.infolist() if not entry.is_dir()]
    checks = dict(line.split("  ", 1)[::-1] for line in
                  (root / "FILES.sha256").read_text(encoding="utf-8").splitlines())
    if len(files) != 626 or len(checks) != 626:
        raise SystemExit("Unexpected file count.")
    for item in files:
        if hashlib.sha256(archive.read(item)).hexdigest() != checks.get(item.filename):
            raise SystemExit("Mismatch: " + item.filename)
if not out.exists():
    with out.open("xb") as f:
        f.write(data)
print(f"Verified {name} | 626 files | SHA-256 {expected}")
