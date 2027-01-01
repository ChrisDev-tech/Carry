"""Check the real Carry terminal animation against delayed mock planners and servers."""
from pathlib import Path
import os
import pexpect
import re
import shutil
import struct
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[1]
frames="⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

def gguf(arch, experts):
    """Build only the exact metadata needed to select the mock engine."""
    def st(s):return struct.pack("<Q",len(s))+s
    return (struct.pack("<4sIQQ",b"GGUF",3,0,2)+st(b"general.architecture")+
            struct.pack("<I",8)+st(arch)+st(arch+b".expert_count")+struct.pack("<II",4,experts))

def animated(text):
    """Require multiple distinct frames, not a single printed braille character."""
    return len(set(text)&set(frames))>=3

def fixture(home):
    """Create both installed-engine layouts without depending on CUDA or user files."""
    data=home/"data"; data.mkdir()
    runtime=home/"Applications/Carry-Strata"
    lane=runtime/"nemochonk-pr10138"
    for name in ("serve.sh","build/strata","autofit.py","strata_profile.py","logs/.keep",
                 "nemochonk-pr10138/build/strata-nemochonk","nemochonk-pr10138/serve-autofit.py"):
        p=runtime/name;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text("#!/bin/sh\nexit 1\n");p.chmod(0o700)
    python=runtime/"env/bin/python"
    python.parent.mkdir(parents=True);python.symlink_to(sys.executable)
    # First-run planner takes enough time to verify animation before the launcher exists.
    planner="import time\ntime.sleep(.45)\nprint(65536, 4200, 3584)\n"
    (runtime/"strata_profile.py").write_text(planner)
    (lane/"autofit.py").write_text(planner)
    launcher="""#!/usr/bin/python3
import json,os,sys,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
_,_,ready,model,base,name=sys.argv
Path(base,'launch-pid').write_text(str(os.getpid()))
time.sleep(.45)
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  self.send_response(200);self.end_headers()
  self.wfile.write(json.dumps({'engine':{'max_context':65536,'expert_slots':4200}} if self.path=='/metrics' else {'data':[{'id':name}]}).encode())
 def do_POST(self):
  body=json.loads(self.rfile.read(int(self.headers['content-length'])))
  assert 16000<=body['max_tokens']<=61440
  self.send_response(200);self.end_headers()
  time.sleep(.45)
  self.wfile.write(b'data: {"choices":[{"delta":{"content":"LOADING_OK"}}]}\\n\\ndata: [DONE]\\n\\n')
server=HTTPServer(('127.0.0.1',0),Handler)
Path(ready).write_text(json.dumps({'pid':os.getpid(),'bound_port':server.server_port}))
server.serve_forever()
"""
    for p in (runtime/"serve.sh",lane/"serve-autofit.sh"):
        p.write_text(launcher);p.chmod(0o700)
    exe=home/"Carry";shutil.copy2(root/"Carry",exe)
    env=dict(os.environ,HOME=str(home),CARRY_DATA=str(data),TERM="xterm",LC_ALL="C.UTF-8")
    return exe,data,env

with tempfile.TemporaryDirectory() as d:
    home=Path(d);exe,data,env=fixture(home)
    for arch,count,planning,loading in ((b"qwen4exp",256,"Strata: checking AutoFit","Loading Strata"),
                                        (b"nemochonk",512,"NemoChonk: checking AutoFit","Loading NemoChonk")):
        # Long name is intentional: status must not depend on cursor save/restore across wraps.
        model=data/(arch.decode()+"-"+("long-model-name-"*8)+".gguf")
        model.write_bytes(gguf(arch,count))
        (data/"carry.settings").write_text(f'"{model}"\nengine=strata\n')
        p=pexpect.spawn(str(exe),["test"],cwd=d,env=env,encoding="utf-8",timeout=12,dimensions=(25,60))
        try:
            p.expect_exact(planning)
            p.expect_exact(loading)
            assert animated(p.before),p.before
            p.expect_exact("Working...")
            assert animated(p.before),p.before
            p.expect_exact("LOADING_OK")
            assert animated(p.before),p.before
            p.expect(pexpect.EOF)
        finally:p.close(force=True)
        assert p.exitstatus==0
        # Redirected output is regular text: no terminal control or repeated frames.
        r=subprocess.run([exe,"test"],cwd=d,env=env,text=True,capture_output=True,timeout=12)
        assert r.returncode==0 and "LOADING_OK" in r.stdout,(r.stdout,r.stderr)
        assert r.stderr.count(planning)==1 and r.stderr.count(loading)==1
        assert "\x1b" not in r.stderr and not (set(r.stderr)&set(frames)),r.stderr
    # Cancel inside the real first-run probe; do not start an engine or leave terminal output active.
    marker=data/"logs"/"launch-pid";marker.unlink(missing_ok=True)
    (home/"Applications/Carry-Strata/nemochonk-pr10138/autofit.py").write_text("import time\ntime.sleep(10)\n")
    p=pexpect.spawn(str(exe),["test"],cwd=d,env=env,encoding="utf-8",timeout=12,dimensions=(25,60))
    try:
        p.expect_exact("NemoChonk: checking AutoFit")
        p.expect_exact("⠙")
        p.sendcontrol("c")
        p.expect_exact("Interrupted.")
        assert "Loading NemoChonk" not in p.before
        p.expect(pexpect.EOF)
    finally:p.close(force=True)
    assert p.exitstatus==130 and not marker.exists()
    # Abort each remaining stage and require managed child cleanup before exit.
    lane=home/"Applications/Carry-Strata/nemochonk-pr10138"
    (lane/"autofit.py").write_text("print(65536, 4200, 3584)\n")
    launch=lane/"serve-autofit.sh";original=launch.read_text()
    for phase,script in (("Loading NemoChonk",original.replace("time.sleep(.45)","time.sleep(10)",1)),
                         ("Working...",original.replace("  time.sleep(.45)","  time.sleep(10)",1))):
        launch.write_text(script)
        marker.unlink(missing_ok=True)
        p=pexpect.spawn(str(exe),["test"],cwd=d,env=env,encoding="utf-8",timeout=12,dimensions=(25,60))
        try:
            p.expect_exact(phase)
            p.expect_exact("⠙")
            p.sendcontrol("c")
            p.expect_exact("Interrupted.")
            p.expect(pexpect.EOF)
        finally:p.close(force=True)
        assert p.exitstatus==130 and marker.exists(),phase
        assert not (Path("/proc")/marker.read_text()).exists(),phase
        assert not list(data.glob("ready-*.json")),phase
print("PASS: Qwen/NemoChonk delayed planner, readiness and generation animate; redirected output plain; Ctrl-C stops and cleans up all three stages.")
