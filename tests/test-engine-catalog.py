"""Exercise independent engine selection, verified imports and CPU-only routing."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile

import pexpect

ROOT = Path(__file__).resolve().parents[1]
FITTER = """#!/usr/bin/python3
import json,sys
from pathlib import Path
Path('custom-fitter.json').write_text(json.dumps(sys.argv))
assert '--offline' in sys.argv and '--no-repack' in sys.argv
assert sys.argv[sys.argv.index('--device')+1]=='none'
print('Host 400 20 30')
"""
SERVER = """#!/usr/bin/python3
import json,os,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer
Path('custom-server.json').write_text(json.dumps(sys.argv))
if os.getenv('CARRY_TEST_NO_UNIX')=='1':sys.exit(1)
assert '--offline' in sys.argv and '--no-agent' in sys.argv
assert '--port' not in sys.argv
assert sys.argv[sys.argv.index('--device')+1]=='none'
host=Path(sys.argv[sys.argv.index('--host')+1])
assert host.is_absolute() and host.parent.stat().st_mode & 0o077==0
class Handler(BaseHTTPRequestHandler):
    def address_string(self): return "local"  # Unix peers have no IP address.
    def authorized(self):
        if self.headers.get('Authorization')!='Bearer '+os.environ['LLAMA_API_KEY']:
            self.send_response(401);self.end_headers();return False
        return True
    def write(self,data):
        self.send_response(200);self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if not self.authorized():return
        if self.path=='/props':
            self.write(json.dumps({'model_path':sys.argv[sys.argv.index('-m')+1],
                'default_generation_settings':{'n_ctx':int(sys.argv[sys.argv.index('-c')+1])}}).encode())
        else:self.write(b'{"data":[{"id":"local"}]}')
    def do_POST(self):
        if not self.authorized():return
        request=json.loads(self.rfile.read(int(self.headers['content-length'])))
        if self.path=='/apply-template':self.write(b'{"prompt":"test"}')
        elif self.path=='/tokenize':self.write(b'{"tokens":[1,2,3]}')
        else:
            assert self.path=='/v1/chat/completions'
            assert request['max_tokens']==20000
            self.write(b'data: {"choices":[{"delta":{"content":"CUSTOM_OK"},"finish_reason":"stop"}]}\\n\\ndata: [DONE]\\n\\n')
UnixStreamServer(str(host),Handler).serve_forever()
"""

def gguf(path, architecture="llama"):
    """Create a metadata-only GGUF for routing and fitter fixtures."""
    def string(value):
        return struct.pack("<Q", len(value)) + value
    arch = architecture.encode()
    path.write_bytes(struct.pack("<4sIQQ", b"GGUF", 3, 0, 2)
                     + string(b"general.architecture") + struct.pack("<I", 8) + string(arch)
                     + string(arch+b".context_length")+struct.pack("<II", 4, 65536))

def make_engine(path, identifier, devices=("cpu",), architecture="llama"):
    """Create a version-one package with declared file digests."""
    files={"bin/llama-fit-params": FITTER, "bin/llama-server": SERVER}
    if "vulkan" in devices:
        files["gpu/libggml-vulkan.so"]="not a real backend"
    hashes={}
    for name,value in files.items():
        p=path/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(value)
        p.chmod(0o700 if name.startswith("bin/") else 0o600)
        hashes[name]=hashlib.sha256(p.read_bytes()).hexdigest()
    manifest=dict(schema=1, protocol="carry-llama-v1", id=identifier,name="Demo engine",
                  max_context=32768, devices=list(devices), architectures=[architecture],
                  mtp=False, files=hashes)
    (path/"manifest.json").write_text(json.dumps(manifest))
    return manifest

with tempfile.TemporaryDirectory() as name:
    work=Path(name)
    data=work/"data"
    models=data/"models"
    models.mkdir(parents=True)
    model=models/"fixture.gguf"
    gguf(model)
    prefs=data/"carry.settings"
    prefs.write_text('"models/fixture.gguf"\nengine=llama\ncontext=32768\nlayers=0\n')
    exe=work/"Carry"
    shutil.copy(ROOT/"Carry",exe)
    env=dict(os.environ,HOME=name,CARRY_DATA=str(data),TERM="xterm")
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(work/"probe.sock"))
        (work/"probe.sock").unlink()
        has_unix=True
    except OSError:
        has_unix=False
        env["CARRY_TEST_NO_UNIX"]="1"
    package=work/"package"
    make_engine(package,"demo-v1")

    def command(*args, expected=0, **extra_env):
        """Invoke a terminal command using the isolated executable and environment."""
        p=subprocess.run([exe,*args],cwd=work,env=dict(env,**extra_env),capture_output=True,text=True,timeout=20)
        assert p.returncode==expected,(p.stdout,p.stderr)
        return p

    imported=command("/import-engine "+str(package))
    assert "no engine executed or activated" in imported.stdout
    installed=data/"engine-pack/custom/demo-v1"
    assert installed.is_dir()
    assert not (work/"custom-fitter.json").exists() and not (work/"custom-server.json").exists()
    assert "engine=llama" in prefs.read_text() and "custom:" not in prefs.read_text()
    assert "demo-v1" in command("/engines").stdout
    duplicate=command("/import-engine "+str(package),expected=1)
    assert "already exists" in duplicate.stderr
    assert (installed/"manifest.json").read_text()==(package/"manifest.json").read_text()

    # Selecting through E changes neither GGUF nor settings until outer Enter.
    c=pexpect.spawn(str(exe),["--config"],cwd=name,env=env,encoding="utf-8",timeout=12,dimensions=(26,120))
    try:
        c.expect_exact("P paste GGUF path")
        c.send("e");c.expect_exact("Select engine")
        for _ in range(3):c.send("\x1bOB")
        c.send("\n");c.expect_exact("Select trusted custom engine")
        c.send("y");c.expect_exact("Custom adapter")
        c.send("c24096\n\n")
        c.expect_exact("Carry > ")
        assert prefs.read_text().startswith('"models/fixture.gguf"')
        assert "engine-choice=custom:demo-v1" in prefs.read_text()
        assert "engine-profile=llama 32768 0 0" in prefs.read_text()
        assert "engine-profile=custom:demo-v1 24096 -1 0" in prefs.read_text()
        assert not (work/"custom-server.json").exists() and not (work/"custom-fitter.json").exists()
        c.sendline("/engine llama");c.expect_exact("Selected engine: llama")
        c.expect_exact("Carry > ")
        assert "context=32768" in prefs.read_text()
        c.sendline("/engine custom:demo-v1");c.expect_exact("Run trusted custom code")
        c.sendline("y");c.expect_exact("Selected engine: custom:demo-v1");c.expect_exact("Carry > ")
        assert "context=24096" in prefs.read_text()
        c.sendline("/stop");c.expect(pexpect.EOF)
    finally:c.close(force=True)

    result=command("hello",expected=0 if has_unix else 1)
    assert (work/"custom-fitter.json").is_file() and (work/"custom-server.json").is_file(),(result.stdout,result.stderr)
    args=json.loads((work/"custom-server.json").read_text())
    assert args[args.index("-c")+1]=="24096"
    assert args[args.index("--device")+1]=="none"
    assert "--offline" in args and "--no-agent" in args and "--port" not in args
    if has_unix:assert "CUSTOM_OK" in result.stdout
    else:assert "Loading failed" in result.stderr

    # A changed imported executable cannot be run, even from the saved explicit choice.
    (installed/"bin/llama-server").write_text("changed")
    (work/"custom-fitter.json").unlink()
    result=command("hello",expected=1)
    assert "checksum mismatch" in result.stderr and not (work/"custom-fitter.json").exists()

    # Undeclared dynamic libraries and symlinks are also rejected before any executable runs.
    (installed/"bin/llama-server").write_text(SERVER)
    extra=installed/"bin/extra.so"
    extra.write_text("undeclared")
    assert "Undeclared engine file" in command("hello",expected=1).stderr
    assert not (work/"custom-fitter.json").exists()
    extra.unlink();extra.symlink_to(package/"bin/llama-server")
    assert "Unexpected symlink" in command("hello",expected=1).stderr
    assert not (work/"custom-fitter.json").exists()
    extra.unlink()

    bad=work/"bad-package"
    manifest=make_engine(bad,"bad-v1")
    manifest["files"]["../escape"]="0"*64
    (bad/"manifest.json").write_text(json.dumps(manifest))
    assert "Invalid engine file path" in command("/import-engine "+str(bad),expected=1).stderr
    manifest=make_engine(bad,"bad-v1")
    (bad/"bin/llama-server").unlink()
    (bad/"bin/llama-server").symlink_to(package/"bin/llama-server")
    assert "symlinks are not allowed" in command("/import-engine "+str(bad),expected=1).stderr

    # CPU-only marker is independent of settings and the inherited environment.
    command("/engine llama")
    (work/"carry-edition").write_text("cpu\n")
    blocked=command("/engine strata",expected=1,CARRY_EDITION="full")
    assert "CPU-only edition" in blocked.stderr
    blocked=command("--install-strata",expected=1,CARRY_EDITION="full")
    assert "CPU-only edition" in blocked.stderr
    prefs.write_text('"models/fixture.gguf"\nengine-choice=strata\nengine=strata\n')
    assert "CPU-only edition" in command("hello",expected=1,CARRY_EDITION="full").stderr
    # A corrupted imported file is rejected at load, and the original route remains selectable.
    choices=command("/engines").stdout
    assert "demo-v1" in choices and "auto" in choices and "llama" in choices
    print("PASS: verified engine import, independent selector/profile persistence, CPU edition restriction, non-executing metadata, tamper/symlink/traversal refusal, and actual fitted launch route.")
    if not has_unix:print("Unix socket inference unavailable on this host; verified launch argv and clean failure instead.")
