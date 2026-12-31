"""Read-only updater check uses the one version manifest and no live network in tests."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("check_upstream",root/"engines/check.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
manifest=json.loads((root/"engines/upstreams.json").read_text())
calls=[]
def mock_commit(repo):
    calls.append(repo)
    return manifest["llama"]["revision"] if repo==manifest["llama"]["repository"] else "a"*40

capture=io.StringIO()
with patch.object(module,"upstream_commit",side_effect=mock_commit),contextlib.redirect_stdout(capture):
    assert module.check_upstreams()
report=capture.getvalue()
assert len(calls)==len(set(calls))==3,calls
for component,pin in manifest.items():
    assert component+" (" in report and pin["revision"] in report
assert "compatibility not verified" in report and "No engines downloaded or replaced" in report
with patch.object(module,"upstream_commit",side_effect=OSError("offline")),contextlib.redirect_stdout(io.StringIO()):
    assert not module.check_upstreams()
print("PASS: one source of upstream pins, separate candidate status, no downloads.")
