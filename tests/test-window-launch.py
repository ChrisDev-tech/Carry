"""Verify the one-use launch manifest preserves exact bytes and never invokes a shell."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

header=Path(__file__).resolve().parents[1]/"src/windows.hpp"
helper=header.read_text().split('helper<<R"py(',1)[1].split(')py"',1)[0]
with tempfile.TemporaryDirectory(prefix="carry-window-args-") as d:
    p=Path(d); work=p/"folder with spaces;$(touch wrong)"
    work.mkdir()
    script=p/"launch.py";script.write_text(helper)
    echo=p/"echo args.py";echo.write_text("import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:]]))")
    spec=p/"launch.json"
    values=[";","end;","literal ; $(touch unwanted)","a'b","two words","-option","é"]
    spec.write_text(json.dumps({"folder":str(work),"argv":[sys.executable,str(echo),*values]}))
    result=subprocess.run([sys.executable,"-I","-B",str(script),str(spec)],check=True,text=True,capture_output=True,timeout=10)
    assert json.loads(result.stdout)==[str(work),values]
    assert not spec.exists() and not (work/"unwanted").exists() and not (p/"wrong").exists()
print("PASS: one-use private manifest exact argv/cwd, no shell interpretation.")
