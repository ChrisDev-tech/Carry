"""Governor patch is exact-anchor, stage-only and refuses already modified sources."""
from pathlib import Path
import importlib.util
import tempfile

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("governor_patch",root/"native/apply_server_patch.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
with tempfile.TemporaryDirectory() as tmp:
    tree=Path(tmp)
    target=tree/"tools/server/server-context.cpp"
    target.parent.mkdir(parents=True)
    target.write_text(module.DECODE+"\n")
    try:module.apply_governor(tree)
    except ValueError:pass
    else:raise AssertionError("Missing include anchor accepted")
    assert set(target.parent.iterdir())=={target}
    target.write_text(module.INCLUDE+"\n"+module.DECODE+"\n")
    module.apply_governor(tree)
    result=target.read_text()
    assert result.count('include "server_governor.hpp"')==1 and result.count("carry_native_tick(ctx_tgt);")==1
    try:module.apply_governor(tree)
    except ValueError:pass
    else:raise AssertionError("Governor patched twice")
    assert target.read_text()==result
print("PASS: governor patch validates both anchors and refuses double patch.")
