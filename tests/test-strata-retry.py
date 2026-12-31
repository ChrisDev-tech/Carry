"""An explicit AutoFit retry clears a transient Strata plan rejection."""
import os
from pathlib import Path
import pexpect
import shutil
import struct
import sys
import tempfile

root=Path(__file__).resolve().parents[1]
def st(b):return struct.pack("<Q",len(b))+b

with tempfile.TemporaryDirectory() as d:
    home=Path(d);exe=home/"Carry";shutil.copy(root/"Carry",exe)
    data=home/"data";data.mkdir()
    model=data/"qwen.gguf"
    model.write_bytes(struct.pack("<4sIQQ",b"GGUF",3,0,2)+st(b"general.architecture")+struct.pack("<I",8)+st(b"qwen4exp")+st(b"qwen4exp.expert_count")+struct.pack("<II",4,256))
    (data/"carry.settings").write_text(f'"{model}"\nengine=strata\n')
    rt=home/"Applications/Carry-Strata"
    for name in ("serve.sh","build/strata","autofit.py","strata_profile.py"):
        p=rt/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("#!/bin/sh\nexit 1\n");p.chmod(0o700)
    (rt/"env/bin").mkdir(parents=True);(rt/"env/bin/python").symlink_to(sys.executable)
    (rt/"strata_profile.py").write_text("from pathlib import Path\nprint('32768 2600 3518' if Path.home().joinpath('retry-ok').exists() else '-1 0 0 temporary resource failure')\n")
    env=dict(os.environ,HOME=d,CARRY_DATA=str(data),TERM="xterm")
    c=pexpect.spawn(str(exe),["--config"],cwd=d,env=env,encoding="utf8",timeout=12,dimensions=(26,120))
    try:
        c.expect_exact("automatic llama.cpp fallback")
        (home/"retry-ok").touch()
        c.send("ha")
        c.expect_exact("Strata MoE AutoFit")
        c.expect_exact("32768")
        c.send("q");c.expect(pexpect.EOF)
    finally:c.close(force=True)
print("PASS: explicit AutoFit retries a previously rejected Strata plan.")
