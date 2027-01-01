"""External Strata selection and relocated sidecar: real Carry and harmless local API fixture."""
from pathlib import Path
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
group=Path("/sys/fs/cgroup")/Path("/proc/self/cgroup").read_text().split("0::/",1)[1].splitlines()[0]
assert int((group/"memory.max").read_text())>0 and (group/"memory.swap.max").read_text().strip()=="0"
if model.endswith("qwen.gguf"):
 assert "CARRY_NEMO_THREADS" not in os.environ
 assert "STRATA_NO_AUTO_CONVERSATION_CACHE" not in os.environ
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
    binary=root/"squashfs-root";binary.mkdir()
    exe=binary/"Carry";shutil.copy2(ROOT/"Carry",exe)
    old=root/"Old portable location";old.mkdir()
    app=old/"Carry.AppImage";app.touch()
    runtime=old/"Carry-Strata";fixture_runtime(runtime)
    env=dict(os.environ,HOME=str(home),TERM="xterm",APPIMAGE=str(app))
    for key in ("CARRY_NEMO_THREADS","STRATA_NO_AUTO_CONVERSATION_CACHE","CARRY_STRATA_ROOT","CARRY_STRATA_SETUP","CARRY_DATA","CARRY_EDITION"):
        env.pop(key,None)
    def run(*args, expected=0, **overrides):
        """Invoke the actual Carry CLI without an external network or real GPU."""
        result=subprocess.run([exe,*args],cwd=root,env=dict(env,**overrides),stdin=subprocess.DEVNULL,
                              capture_output=True,text=True,timeout=20)
        assert result.returncode==expected,(result.stdout,result.stderr)
        return result

    # An arbitrary unmarked adjacent runtime or dropped installer is not selected.
    setup=old/"Carry-Strata-setup";setup.mkdir()
    (setup/"install.py").write_text("raise AssertionError('must not execute an unrequested sidecar')\n")
    assert "optional external runtime" in run("--install-strata",expected=1).stderr
    (runtime/"complete").write_text("0"*40+"\n")
    (runtime/"complete").chmod(0o600)
    assert "optional external runtime" in run("--install-strata",expected=1).stderr
    (runtime/"runtime-protocol").write_text("wrong-protocol\n")
    (runtime/"runtime-protocol").chmod(0o600)
    assert "optional external runtime" in run("--install-strata",expected=1).stderr

    # Explicit selection remains possible for a user-trusted existing runtime.
    assert str(runtime) in run("--install-strata",CARRY_STRATA_ROOT=str(runtime)).stdout
    assert "optional external runtime" in run("--install-strata",expected=1,CARRY_STRATA_ROOT=str(root/"missing")).stderr

    (runtime/"runtime-protocol").write_text("carry-strata-v1\n")
    assert str(runtime) in run("--install-strata").stdout
    # Reject an otherwise valid sidecar if its directory or completion marker is group-writable.
    runtime.chmod(0o770)
    assert "optional external runtime" in run("--install-strata",expected=1).stderr
    runtime.chmod(0o700)
    (runtime/"complete").chmod(0o660)
    assert "optional external runtime" in run("--install-strata",expected=1).stderr
    (runtime/"complete").chmod(0o600)
    (runtime/"serve.sh").chmod(0o777)
    assert "optional external runtime" in run("--install-strata",expected=1).stderr
    (runtime/"serve.sh").chmod(0o700)
    assert "CPU-only" in run("--install-strata",expected=1,CARRY_EDITION="cpu").stderr

    # Move the entire portable tree. APPIMAGE points to its new outer location.
    data=old/"TempFiles Carry";(data/"models").mkdir(parents=True)
    for name,arch,experts in (("qwen.gguf",b"qwen4exp",256),("nano.gguf",b"nemochonk",512)):
        (data/"models"/name).write_bytes(gguf(arch,experts))
    moved=root/"New portable location";old.rename(moved)
    data=moved/"TempFiles Carry";env["APPIMAGE"]=str(moved/"Carry.AppImage")
    env["CARRY_DATA"]=str(data)
    for name,expected_ctx,route in (("qwen.gguf",98304,"Strata CUDA"),("nano.gguf",65536,"Strata NemoChonk")):
        (data/"carry.settings").write_text(f'"models/{name}"\nengine=strata\n')
        result=run("say hello")
        assert "EXTERNAL_OK" in result.stdout and route in result.stderr and f"context {expected_ctx}" in result.stderr,(result.stdout,result.stderr)
        assert (data/"logs"/"carry-server.log").is_file() and not (data/"carry-server.log").exists() and not list(data.glob("ready-*.json"))
    assert not old.exists()

    # Native binary's data path is not redirected by an unrelated stale dist AppImage.
    env.pop("APPIMAGE");env.pop("CARRY_DATA")
    direct= binary/"Carry-data";(direct/"models").mkdir(parents=True)
    (direct/"models/qwen.gguf").write_bytes(gguf(b"qwen4exp",256))
    (direct/"carry.settings").write_text('"models/qwen.gguf"\nengine=strata\n')
    (binary/"dist").mkdir();(binary/"dist/Carry.AppImage").touch()
    result=run("say hello",CARRY_DATA=str(direct),CARRY_STRATA_ROOT=str(moved/"Carry-Strata"))
    assert "EXTERNAL_OK" in result.stdout and (direct/"logs"/"carry-server.log").is_file()
    assert not (binary/"dist/TempFiles Carry").exists()

    # Existing home runtime still works without a portable sidecar.
    legacy=home/"Applications/Carry-Strata";fixture_runtime(legacy)
    assert str(legacy) in run("--install-strata").stdout

print("PASS: external Strata runtime discovery, explicit trust, moved Qwen/Nemo routes, CPU exclusion, active profile data, legacy fallback.")
