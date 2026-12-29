"""Install pinned x86-64 English Whisper recognition files outside the checkout."""
import argparse
import hashlib
from pathlib import Path
import platform
import shutil
import tarfile
import tempfile
from urllib.request import urlopen

from voice_worker import ARCHIVE, HOME, MODEL, VAD, WHISPER, installed

RELEASE = "b5907"
ARCHIVE_URL = f"https://github.com/ggml-org/whisper.cpp/releases/download/{RELEASE}/{ARCHIVE}"
ARCHIVE_SHA = "a6199027fe5b4239c84171d2bca4c0ff44ec86a515494d5a39b237b212d429bd"
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/" + MODEL.name
MODEL_SHA = "bfdff4894dcb76bbf647d56263ea2a96645423f1669176f4844a1bf8e478ad30"
VAD_URL = "https://huggingface.co/ggml-org/whisper-vad/resolve/main/" + VAD.name
VAD_SHA = "2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987"
LIBRARIES = ("libwhisper.so", "libggml.so", "libggml-base.so", "libggml-cpu-")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def fetch(directory, cache, name, url, expected):
    path = (cache or directory)/name
    if not cache:
        if path.exists():
            raise FileExistsError(path)
        with urlopen(url, timeout=180) as reply, path.open("xb") as out:
            shutil.copyfileobj(reply, out)
    if digest(path) != expected:
        raise ValueError("Voice package checksum mismatch")
    return path


def extract_libraries(archive, stage):
    """Extract only the shared libraries and licence, preserving safe relative links."""
    prefix = "whisper-bin-ubuntu-x64/"
    with tarfile.open(archive, "r:gz") as bundle:
        for member in bundle.getmembers():
            if not member.name.startswith(prefix) or "/" in member.name[len(prefix):]:
                continue
            base = member.name[len(prefix):]
            if base != "LICENSE" and not base.startswith(LIBRARIES):
                continue
            if member.issym():
                if not member.linkname or "/" in member.linkname or member.linkname in (".", ".."):
                    raise ValueError("Unsafe voice archive link")
            elif not member.isfile():
                continue
            bundle.extract(member, path=stage.parent, filter="data")
    extracted = stage.parent/"whisper-bin-ubuntu-x64"
    extracted.rename(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path,
                        help="Offline folder with the Whisper archive, model and VAD files")
    args = parser.parse_args()
    if installed():
        print("Local voice already installed")
        return
    if platform.machine() != "x86_64" or platform.system() != "Linux":
        raise SystemExit("Voice package requires Linux x86-64")
    HOME.parent.mkdir(parents=True, exist_ok=True)
    HOME.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME.parent) as tmp:
        root = Path(tmp)
        archive = fetch(root, args.cache, ARCHIVE, ARCHIVE_URL, ARCHIVE_SHA)
        model = fetch(root, args.cache, MODEL.name, MODEL_URL, MODEL_SHA)
        vad = fetch(root, args.cache, VAD.name, VAD_URL, VAD_SHA)
        stage = root/"whisper"
        extract_libraries(archive, stage)
        for source in (model, vad):
            if args.cache:
                shutil.copyfile(source, stage/source.name)
            else:
                source.rename(stage/source.name)
        target = WHISPER
        if target.exists() or target.is_symlink():
            target.rename(root/"previous")
        stage.rename(target)
    print("Local English voice installed")


if __name__ == "__main__":
    main()
