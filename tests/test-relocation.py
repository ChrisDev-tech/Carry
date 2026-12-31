"""Portable settings must rebind the same model/projector after a copy or move, never a stale path."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="Carry relocation ") as tmp:
    home = Path(tmp)
    env = dict(os.environ, HOME=tmp, TERM="xterm")
    for key in ("CARRY_DATA", "APPIMAGE", "CARRY_EDITION"):
        env.pop(key, None)
    old = home/"Old workspace"/"Project Carry"
    old.mkdir(parents=True)
    shutil.copy2(ROOT/"Carry", old/"Carry")
    model = old/"portable model.gguf"
    projector = old/"portable mmproj.gguf"
    model.write_bytes(b"GGUF")
    projector.write_bytes(b"GGUF")
    def run(folder, *args, lines="/stop\n", status=0):
        """Use the actual launcher without a GUI or model inference, except refusal probes."""
        test_env = env if "APPIMAGE" in env else dict(env,CARRY_DATA=str(folder/"Carry-data"))
        p = subprocess.run([folder/"Carry", *args], env=test_env, cwd=folder, input=lines,
                           text=True, capture_output=True, timeout=15)
        assert p.returncode == status, (p.returncode, p.stdout, p.stderr)
        return p.stdout+p.stderr
    def settings(folder):
        return folder/"Carry-data/carry.settings"

    run(old, "--model", str(model), lines=f'/projector "{projector}"\n/vision on\n/stop\n')
    assert str(model) in settings(old).read_text() and str(projector) in settings(old).read_text()
    assert "portable-app-root=" in settings(old).read_text()
    # Copy first: old files still exist, but the moved copy must use its own associated files.
    new = home/"New USB mount"/"Renamed Carry"
    new.parent.mkdir()
    shutil.copytree(old,new)
    current_model = new/model.name
    current_projector = new/projector.name
    text = run(new, lines="/projector\n/thinking on\n/stop\n")
    assert str(current_projector) in text and "Vision" in text
    saved = settings(new).read_text()
    assert str(current_model) in saved and str(current_projector) in saved
    assert str(old) not in saved and "vision=on" in saved
    shutil.rmtree(old)
    assert str(current_projector) in run(new, lines="/projector\n/stop\n")

    # A true external absolute path is still usable following relocation.
    external = home/"External library"/"external.gguf"
    external.parent.mkdir()
    external.write_bytes(b"GGUF")
    run(new,"--model",str(external))
    assert str(external) in settings(new).read_text()
    relocated = home/"Third location";shutil.move(new,relocated)
    assert external.name in run(relocated)
    assert str(external) in settings(relocated).read_text()

    data = relocated/"Carry-data"
    local = data/"models"/"nested"/"legacy.gguf"
    local.parent.mkdir(parents=True,exist_ok=True)
    local.write_bytes(b"GGUF")
    # Recover exact old data-directory suffixes even without the new saved root metadata.
    settings(relocated).write_text('"/gone/TempFiles Carry/models/nested/legacy.gguf"\nthinking=on\n')
    assert local.name in run(relocated,lines="/thinking off\n/stop\n")
    assert settings(relocated).read_text().startswith('"models/nested/legacy.gguf"\n')
    # Two local candidates with the same basename must not turn a missing model into Local API.
    (relocated/"legacy.gguf").write_bytes(b"GGUF")
    settings(relocated).write_text('"/gone/elsewhere/legacy.gguf"\n')
    text=run(relocated,"hello",status=1)
    assert "Saved GGUF is unavailable" in text and "127.0.0.1" not in text
    run(relocated,lines="/thinking on\n/stop\n")
    assert settings(relocated).read_text().startswith('"/gone/elsewhere/legacy.gguf"\n')
    # Missing relative model selections get the same protection when several choices exist.
    (data/"models"/"other.gguf").write_bytes(b"GGUF")
    settings(relocated).write_text('"models/removed.gguf"\n')
    assert "Saved GGUF is unavailable" in run(relocated,"hello",status=1)
    # Copy/paste absolute path stays supported and resolves to the portable relative path.
    run(relocated,"--model",str(local))
    assert settings(relocated).read_text().startswith('"models/nested/legacy.gguf"\n')
    # Explicit Local API remains explicit, also with a moved previous GGUF reference.
    settings(relocated).write_text('"" 12233\nprevious-gguf="'+str(old/model.name)+'"\n')
    assert "127.0.0.1:12233" in run(relocated)
    # APPIMAGE points to the outer portable launcher, not to the location of the mounted binary.
    mounted=home/"mount fixture";mounted.mkdir();shutil.copy2(ROOT/"Carry",mounted/"Carry")
    outer=home/"image old";outer.mkdir();(outer/"TempFiles Carry").mkdir()
    image_model=outer/"image model.gguf";image_model.write_bytes(b"GGUF")
    image_projector=outer/"image mmproj.gguf";image_projector.write_bytes(b"GGUF")
    env.update(APPIMAGE=str(outer/"Carry.AppImage"),CARRY_DATA=str(outer/"TempFiles Carry"))
    run(mounted,"--model",str(image_model),lines=f'/projector "{image_projector}"\n/vision on\n/stop\n')
    new_outer=home/"image new";shutil.move(outer,new_outer)
    env.update(APPIMAGE=str(new_outer/"Carry.AppImage"),CARRY_DATA=str(new_outer/"TempFiles Carry"))
    text=run(mounted,lines="/projector\n/thinking on\n/stop\n")
    assert str(new_outer/image_projector.name) in text
    assert str(new_outer/image_model.name) in (new_outer/"TempFiles Carry/carry.settings").read_text()
print("PASS: copied/moved application, model/projector rebinding, external library, legacy migration, ambiguous/missing model refusal, paste and Local API.")
