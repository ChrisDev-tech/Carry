"""Managed vision uses only a matching local CPU projector and bypasses text-only Strata."""
import json
import os
import pexpect
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
    p=Path(d);exe=p/"Carry";shutil.copy(root/"Carry",exe)
    data=p/"data";data.mkdir();runtime=p/"runtime";runtime.mkdir()
    model=p/"model.gguf";model.write_bytes(b"GGUF")
    projector=p/"mmproj.gguf";projector.write_bytes(b"GGUF")
    prefs=data/"carry.settings"
    prefs.write_text(f'"{model}"\nengine-choice=auto\nvision=on\nvision-projector="{model}" "{projector}"\ncontext=32768\nlayers=0\nmtp=on\n')
    fit=runtime/"llama-fit-params"
    fit.write_text("#!/bin/sh\nprintf 'Host 400 20 30\\n'\n");fit.chmod(0o700)
    server=runtime/"llama-server"
    server.write_text("""#!/usr/bin/python3
import json,os,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer
Path('launched').write_text(json.dumps(sys.argv))
path=sys.argv[sys.argv.index('--host')+1]
class H(BaseHTTPRequestHandler):
 def address_string(self): return "local"  # Unix peers have no IP address.
 def do_GET(self):
  self.send_response(200);self.end_headers()
  self.wfile.write(json.dumps({'modalities':{'vision':True}} if self.path=='/props' else {'data':[{'id':'local'}]}).encode())
 def do_POST(self):
  body=json.loads(self.rfile.read(int(self.headers['content-length'])))
  if self.path!='/v1/chat/completions':
   self.send_response(404);self.end_headers();return
  self.send_response(200);self.end_headers()
  self.wfile.write(b'data: {"choices":[{"delta":{"content":"TEXT_OK"}}]}\\n\\ndata: [DONE]\\n\\n')
UnixStreamServer(path,H).serve_forever()
""");server.chmod(0o700)
    env=dict(os.environ,HOME=d,CARRY_DATA=str(data),TERM="xterm")
    # Exercise the actual TUI projector prompt, then confirm and exit without loading.
    prefs.write_text(f'"{model}"\nengine-choice=auto\nvision=off\ncontext=32768\nlayers=0\nmtp=on\n')
    c=pexpect.spawn(str(exe),["--config"],cwd=d,env=env,encoding="utf8",timeout=12,dimensions=(26,120))
    try:
        c.expect_exact("H Settings [Show]");c.send("h");c.expect_exact("Vision")
        c.send("rv");c.expect_exact("Path or name:")
        c.sendline(str(projector));c.send("\n");c.expect_exact("Carry > ")
        assert "vision=on" in prefs.read_text() and f'vision-projector="{model}" "{projector}"' in prefs.read_text()
        c.sendline("/exit");c.expect(pexpect.EOF)
    finally:c.close(force=True)
    r=subprocess.run([exe,"test"],cwd=p,env=env,text=True,capture_output=True,timeout=20)
    argv=json.loads((p/"launched").read_text())
    assert argv[argv.index("--mmproj")+1]==str(projector) and "--no-mmproj-offload" in argv and "--offline" in argv
    assert "--spec-type" not in argv and argv[argv.index("--image-max-tokens")+1]=="1024"
    try:
        sock=socket.socket(socket.AF_UNIX);sock.close()
    except OSError:
        assert r.returncode!=0 and "Loading failed" in r.stderr
        print("Private Unix sockets unavailable; verified actual launch args and safe failure.")
    else:
        assert r.returncode==0 and "TEXT_OK" in r.stdout,(r.stdout,r.stderr)
    # Missing/mismatched model projector never starts another runtime.
    (p/"launched").unlink()
    prefs.write_text(f'"{model}"\nengine-choice=auto\nvision=on\ncontext=32768\nlayers=0\n')
    r=subprocess.run([exe,"test"],cwd=p,env=env,text=True,capture_output=True,timeout=10)
    assert r.returncode!=0 and "No matching projector" in r.stderr and not (p/"launched").exists()
print("PASS: matched projector, CPU memory reserve path, offline launch, MTP disabled, missing projector denied.")
