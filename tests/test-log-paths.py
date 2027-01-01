"""Check portable benchmark and qualification log locations without running a real engine."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

source = Path(__file__).resolve().parents[1]
update = runpy.run_path(str(source / "engines/update.py"))
benchmark = runpy.run_path(str(source / "Carry-benchmark.py"))["benchmark"]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    image = root / "Removable disk" / "Carry.AppImage"
    image.parent.mkdir()
    image.touch()
    settings = root / "Separate settings"
    logs = image.parent / "TempFiles Carry/logs"
    env = dict(APPIMAGE=str(image), CARRY_DATA=str(settings))
    with patch.dict(os.environ, env):
        assert update["qualification_log"]("test-cpu") == logs / "qualification-test-cpu.log"
        # A tiny local helper exercises real stdout/stderr redirection and result handling.
        (root / "tools").mkdir()
        (root / "tools/benchmark.cpp").touch()
        (root / "Makefile").write_text('carry-benchmark-helper:\n\tcp /bin/true "$(BENCH_BIN)"\n')
        model = root / "fixture.gguf"
        model.write_bytes(b"GGUF")
        args = SimpleNamespace(model=model, data_dir=settings, hash_model=False)
        host = dict(cpu="test", laptop_model="test", os="test", nvidia=[], gpu_pci=[])
        with patch.dict(benchmark.__globals__, hardware=lambda: host, sample=lambda *_: None), \
             redirect_stdout(StringIO()):
            assert benchmark(args, root, root, "full", image, "") == 0
        paths = list(root.rglob("*.log"))
        assert sorted(p.name for p in paths) == ["build.log", "engine.log"]
        assert all(p.parent.parent == logs for p in paths)
        assert not list(settings.rglob("*.log"))
        logs.rename(logs.with_name("preserved"))
        logs.symlink_to(settings, target_is_directory=True)
        try:
            update["qualification_log"]("test-cpu")
        except ValueError:
            pass
        else:
            raise AssertionError("Should reject a redirected log directory.")
print("PASS: portable benchmark and CPU qualification log paths with separate settings.")
