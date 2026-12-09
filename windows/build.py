"""Build the x64 Windows GUI using the official embeddable CPython distribution."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON_ZIP = "python-3.12.10-embed-amd64.zip"
PYTHON_SHA = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
parser = argparse.ArgumentParser()
parser.add_argument("directory", type=Path, help="Build and output directory")
work = parser.parse_args().directory.resolve()
work.mkdir(parents=True, exist_ok=True)
archive = work / PYTHON_ZIP
if not archive.exists():
    urllib.request.urlretrieve("https://www.python.org/ftp/python/3.12.10/" + PYTHON_ZIP, archive)
if hashlib.sha256(archive.read_bytes()).hexdigest() != PYTHON_SHA:
    raise ValueError("Unexpected Python archive checksum")
wheels = work / "winlibs"
subprocess.run([sys.executable, "-m", "pip", "download", "--only-binary=:all:",
                "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp",
                "-d", str(wheels), "-r", str(ROOT / "windows" / "requirements.lock")], check=True)
bundle = work / "runtime.zip"
with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as out:
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            if name != "python312._pth":
                out.writestr(name, source.read(name))
    out.writestr("python312._pth", "python312.zip\n.\nLib/site-packages\nimport site\n")
    for wheel in sorted(wheels.glob("*.whl")):
        with zipfile.ZipFile(wheel) as source:
            for name in source.namelist():
                if not name.endswith("/"):
                    out.writestr("Lib/site-packages/" + name, source.read(name))
    for name in ("desktop.py", "recognition.py"):
        out.write(ROOT / name, name)
shutil.copyfile(ROOT / "windows/launcher.go", work / "launcher.go")
subprocess.run(["go", "build", "-trimpath", "-ldflags", "-s -w -H=windowsgui",
                "-o", "Ototsuzuri.exe", "launcher.go"], cwd=work, check=True,
               env={**os.environ, "GOOS": "windows", "GOARCH": "amd64", "CGO_ENABLED": "0"})
