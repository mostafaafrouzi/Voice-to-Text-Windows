"""Fetch the two pinned models for source runs and Windows packages."""
import hashlib
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "assets" / "models"
MODELS = {
    "vosk-model-small-fa-0.42": "977cb5faa538f3a835ccfd35f5f6d8284b5c450b89c700b9bd4736b66536ad46",
    "vosk-model-small-en-us-0.15": "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498",
}


def prepare():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, digest in MODELS.items():
        dest = ROOT / name
        if (dest / "am" / "final.mdl").is_file() and (dest / ".verified").is_file():
            continue
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            archive = Path(temp) / "model.zip"
            with urllib.request.urlopen(f"https://alphacephei.com/vosk/models/{name}.zip", timeout=60) as src:
                with archive.open("wb") as out:
                    shutil.copyfileobj(src, out)
            with archive.open("rb") as data:
                if hashlib.file_digest(data, "sha256").hexdigest() != digest:
                    raise ValueError(f"Checksum mismatch for {name}")
            with zipfile.ZipFile(archive) as data:
                data.extractall(temp)
            source = Path(temp) / name
            shutil.copytree(source, dest, dirs_exist_ok=True)
            (dest / ".verified").write_text(digest, encoding="ascii")


if __name__ == "__main__":
    prepare()
