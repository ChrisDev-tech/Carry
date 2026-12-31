"""Check conservative release organization, paired output and no destructive changes."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging/organize-dist.py"


def run(root, *args):
    """Run the actual organizer without relying on the current working directory."""
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *args],
                          check=True, capture_output=True, text=True, timeout=10)


def candidate(parent, batch, names, stamp, data=False):
    """Create a fixture that matches the real completed build directory layout."""
    path = parent / batch
    path.mkdir()
    for name in names:
        image = path / (name + ".AppImage")
        image.write_bytes(name.encode())
        os.utime(image, (stamp, stamp))
        image.with_name(image.name + ".sha256").write_text("fixture")
        stage = path / (name + ".AppDir")
        stage.mkdir()
        (stage / "AppRun").write_text("fixture")
    if data:
        (path / "TempFiles Carry").mkdir()
        (path / "TempFiles Carry/carry.settings").write_text("settings")
    return path


with tempfile.TemporaryDirectory(prefix="Carry dist fixture ") as tmp:
    project = Path(tmp)
    dist = project / "dist"
    candidates = dist / "candidates"
    candidates.mkdir(parents=True)
    old = candidate(candidates, "20261224T120000Z-full.abcd1234", ["Carry"], 1)
    latest = candidate(candidates, "20261225T120000Z-pair.abcd1234", ["Carry", "Carry CPU only"], 10)
    data = candidate(candidates, "20261223T120000Z-cpu.abcd1234", ["Carry CPU only"], 1, True)
    failed = candidates / "20261222T120000Z-full.abcd1234"
    failed.mkdir()
    (failed / ".unverified.AppImage").write_bytes(b"unfinished")
    stable = dist / "Carry.AppImage"
    stable.write_bytes(b"stable")
    legacy = dist / "Carry-vNext-x86_64.AppImage"
    legacy.write_bytes(b"old")
    legacy_hash = dist / (legacy.name + ".sha256")
    legacy_hash.write_text("legacy hash")
    stage = dist / "Carry-fixed.AppDir"
    stage.mkdir()
    (stage / "AppRun").write_text("old stage")
    stateful_stage = dist / "Carry.AppDir"
    stateful_stage.mkdir()
    (stateful_stage / "AppRun").write_text("old stage with user files")
    (stateful_stage / "models").mkdir()
    (stateful_stage / "models/keep.gguf").write_bytes(b"GGUF")
    unknown = dist / "notes"
    unknown.mkdir()
    (unknown / "private.txt").write_text("untouched")
    download = dist / "downloads"
    download.mkdir()
    (download / "Carry.zip").write_bytes(b"download")
    link = dist / "Carry-vNext.AppImage"
    link.symlink_to(unknown)
    before = run(project).stdout
    assert "Preview only" in before and old.name in before and legacy.name in before
    assert old.exists() and legacy.exists() and not (dist / "archive").exists()
    run(project, "--apply")
    archives = list((dist / "archive").iterdir())
    assert len(archives) == 1
    archived = archives[0]
    assert (archived / "candidates" / old.name / "Carry.AppImage").read_bytes() == b"Carry"
    assert (archived / legacy.name).read_bytes() == b"old"
    assert (archived / legacy_hash.name).read_text() == "legacy hash"
    assert (archived / stage.name / "AppRun").read_text() == "old stage"
    assert not old.exists() and not legacy.exists() and not stage.exists()
    assert latest.exists() and failed.exists() and data.exists()
    assert (data / "TempFiles Carry/carry.settings").read_text() == "settings"
    assert (stateful_stage / "models/keep.gguf").read_bytes() == b"GGUF"
    assert stable.read_bytes() == b"stable"
    assert (download / "Carry.zip").read_bytes() == b"download"
    assert link.is_symlink() and (unknown / "private.txt").read_text() == "untouched"
    assert "No recognized" in run(project, "--apply").stdout
    assert len(list((dist / "archive").iterdir())) == 1

print("PASS: preview, conservative archive, latest pair retained, legacy artifacts and user data preserved")
