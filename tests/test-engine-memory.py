"""External Strata selection and relocated sidecar: real Carry and harmless local API fixture."""
from pathlib import Path
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
LAUNCHER=r'''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
_,_,ready,model,base,name=sys.argv
window=int(os.environ["CONTEXT"])
assert os.environ["STRATA_API_KEY"]
assert Path(model).is_file()
class H(BaseHTTPRequestHandler):
 def begin(self):
  assert self.headers["Authorization"]=="Bearer "+os.environ["STRATA_API_KEY"]
  self.send_response(200);self.end_headers()
 def do_GET(self):
  self.begin()
  self.wfile.write(json.dumps({"engine":{"max_context":window,"expert_slots":4200}} if self.path=="/metrics" else {"data":[{"id":name}]}).encode())
 def do_POST(self):
  self.rfile.read(int(self.headers["content-length"]))
  self.begin()
  self.wfile.write(b'data: {"choices":[{"delta":{"content":"EXTERNAL_OK"}}]}\n\ndata: [DONE]\n\n')
server=HTTPServer(("127.0.0.1",0),H)
Path(ready).write_text(json.dumps({"pid":os.getpid(),"bound_port":server.server_port}))
server.serve_forever()
'''

def gguf(arch, experts):
    """Generate only GGUF metadata for the exact route; never load actual weights."""
    def st(value):return struct.pack("<Q",len(value))+value
    return (struct.pack("<4sIQQ",b"GGUF",3,0,3)+st(b"general.architecture")+struct.pack("<I",8)+st(arch)
        +st(arch+b".expert_count")+struct.pack("<II",4,experts)
        +st(arch+b".context_length")+struct.pack("<II",4,1048576))

def fixture_runtime(runtime):
    """Create an inert external runtime shape with a real local authenticated test launcher."""
    for name in ("serve.sh","autofit.py","strata_profile.py","build/strata",
                 "src/terminal/serve/server.py","logs/.keep",
                 "nemochonk-pr10138/serve-autofit.sh","nemochonk-pr10138/serve-autofit.py",
                 "nemochonk-pr10138/autofit.py","nemochonk-pr10138/build/strata-nemochonk"):
        file=runtime/name;file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text("#!/bin/sh\nexit 1\n");file.chmod(0o700)
    # The real installer sets umask 077; the fixture must not inherit a group-writable umask.
    runtime.chmod(0o700)
    (runtime/"env/bin").mkdir(parents=True)
    (runtime/"env/bin/python").symlink_to(sys.executable)
    (runtime/"strata_profile.py").write_text("print(98304,3303,3584)\n")
    (runtime/"serve.sh").write_text(LAUNCHER)
    lane=runtime/"nemochonk-pr10138"
    (lane/"autofit.py").write_text("print(65536,4200,3584)\n")
    (lane/"serve-autofit.sh").write_text(LAUNCHER)


with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);home=root/"home";home.mkdir()
    runtime=root/"Carry-Strata";fixture_runtime(runtime)
    data=root/"TempFiles Carry";(data/"models").mkdir(parents=True)
    env=dict(os.environ,HOME=str(home),TERM="xterm",CARRY_DATA=str(data),CARRY_STRATA_ROOT=str(runtime))
    for key in ("APPIMAGE","CARRY_EDITION"):env.pop(key,None)
    a=data/"models/a.gguf";b=data/"models/b.gguf"
    a.write_bytes(gguf(b"qwen4exp",256));b.write_bytes(a.read_bytes())
    binary=root/"binary";binary.mkdir()
    exe=binary/"Carry";shutil.copy2(ROOT/"Carry",exe)
    state=data/"engine-memory.json"
    def select(model,engine="auto"):
        (data/"carry.settings").write_text(f'"models/{model}"\nengine-choice={engine}\n')
    def run(*args, expected=0, input=None, **extra):
        result=subprocess.run([exe,*args],cwd=root,env=dict(env,**extra),input=input,
                              capture_output=True,text=True,timeout=20)
        assert result.returncode==expected,(result.stdout,result.stderr)
        return result.stdout+result.stderr
    select("a.gguf")
    assert "EXTERNAL_OK" in run("hello")
    records=json.loads(state.read_text())
    assert len(records)==1 and records[0]["route"]=="strata" and records[0]["context"]==98304,records
    assert "Auto: remembered working" in run("hello")
    select("b.gguf")
    assert "Auto: remembered" not in run("hello")
    assert len(json.loads(state.read_text()))==2
    select("a.gguf")
    assert "Auto: remembered working" in run("hello")
    assert "Preferred built-in engine" in run(input="hello\n/engine remember\n/exit\n")
    assert json.loads(state.read_text())[0]["preferred"]
    assert "Auto: remembered preferred" in run("hello")
    # Changed engine files, model file and manual choices cannot reuse old qualification.
    script=runtime/"src/terminal/serve/server.py"
    script.write_text("# changed revision\n")
    assert "Auto: remembered" not in run("hello")
    a.write_bytes(a.read_bytes()+b"\x00")
    assert "Auto: remembered" not in run("hello")
    select("a.gguf","strata")
    assert "Auto: remembered" not in run("hello")
    select("a.gguf")
    assert "Engine memory cleared" in run(input="/engine forget\n/exit\n")
    assert "Auto: remembered" not in run("hello")
    records=json.loads(state.read_text());records[0]["route"]="custom:unknown"
    state.write_text(json.dumps(records))
    assert "Auto: remembered" not in run("hello")
    (runtime/"serve.sh").write_text(LAUNCHER.replace('{"id":name}', '{"id":"wrong-model"}'))
    select("a.gguf")
    result=run("hello",expected=1)
    assert "Strata startup failed" in result and "Falling back to llama.cpp" in result
    assert "Memory planner missing" in result and "EXTERNAL_OK" not in result
    select("a.gguf","strata")
    result=run("hello",expected=1)
    assert "unexpected model" in result and "Falling back to llama.cpp" not in result
    print("PASS: verified response, persisted per model and preference, no reuse after updates or manual selection, forget and untrusted route rejection; incompatible Qwen Strata Auto falls back before inference.")
