"""Approve raw engine discovery, qualify a selected GGUF and seal the copied adapter."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import pexpect

ROOT = Path(__file__).resolve().parents[1]
SERVER = """#!/usr/bin/python3
import sys
from pathlib import Path
marker=Path('server-probes.txt')
with marker.open('a') as f:f.write(' '.join(sys.argv[1:])+'\\n')
assert sys.argv[1:] == ['--help']
print('--offline --host --device --no-ui --no-agent --threads-http --no-repack')
"""
FITTER = """#!/usr/bin/python3
import sys
from pathlib import Path
marker=Path('fitter-probes.txt')
with marker.open('a') as f:f.write(' '.join(sys.argv[1:])+'\\n')
if sys.argv[1:] == ['--help']:
    print('--offline --device --fit-print --no-repack')
else:
    assert '--offline' in sys.argv and '--no-repack' in sys.argv
    assert sys.argv[sys.argv.index('--device')+1]=='none'
    assert sys.argv[sys.argv.index('-c')+1]in ('65536','32768','20096')
    assert '--fit-print' in sys.argv and '-m' in sys.argv
    print('Host 400 20 30')
"""

def gguf(path):
    """Provide model metadata only; the engine fixture never loads tensors."""
    def string(value):
        return struct.pack("<Q", len(value)) + value
    path.write_bytes(struct.pack("<4sIQQ", b"GGUF", 3, 0, 2)
                     + string(b"general.architecture") + struct.pack("<I", 8) + string(b"llama")
                     + string(b"llama.context_length")+struct.pack("<II", 4, 65536))

def create_raw(path, bad=False):
    """Create a flat executable pair with an in-tree library alias, and no manifest."""
    path.mkdir()
    for name,value in (("llama-server",SERVER),("llama-fit-params",FITTER)):
        file=path/name
        file.write_text(value if not bad or name!="llama-fit-params" else FITTER.replace("Host 400 20 30","not a memory estimate"))
        file.chmod(0o700)
    lib=path/"libfixture.so.1"
    lib.write_bytes(b"fixture library")
    (path/"libfixture.so").symlink_to(lib.name)
    (path/"private-not-a-library.txt").write_text("do not import")

with tempfile.TemporaryDirectory() as name:
    work=Path(name)
    data=work/"data"
    models=data/"models"
    models.mkdir(parents=True)
    model=models/"fixture.gguf"
    gguf(model)
    prefs=data/"carry.settings"
    prefs.write_text('"models/fixture.gguf"\nengine-choice=llama\n')
    exe=work/"Carry"
    shutil.copy(ROOT/"Carry",exe)
    env=dict(os.environ,HOME=name,CARRY_DATA=str(data),TERM="xterm",CARRY_EDITION="cpu")
    package=work/"raw engine"
    create_raw(package)
    def probes():
        """Return the files recording only actual executed probes."""
        return (work/"server-probes.txt",work/"fitter-probes.txt")
    def cli(*args):
        return subprocess.run([exe,*args],cwd=work,env=env,capture_output=True,text=True,timeout=20)
    rejected=cli('/import-engine "'+str(package)+'"')
    assert rejected.returncode!=0 and "interactively" in rejected.stderr
    assert not any(x.exists() for x in probes())
    assert not (data/"engine-pack").exists()

    # Real TUI path selection: declining does not execute or import the unknown engine.
    c=pexpect.spawn(str(exe),["--config"],cwd=name,env=env,encoding="utf-8",timeout=30,dimensions=(26,120))
    try:
        c.expect_exact("P paste GGUF path")
        c.send("e");c.expect_exact("Select engine")
        c.send("i");c.expect_exact("Path or name:")
        c.sendline(str(package));c.expect_exact("Run trusted engine help and memory probes")
        c.send("n");c.expect_exact("I Import/recognize engine folder")
        assert not any(x.exists() for x in probes())
        c.send("i");c.expect_exact("Path or name:")
        c.sendline(str(package));c.expect_exact("Run trusted engine help and memory probes")
        c.send("y");c.expect_exact("Fit verified; imported only.")
        c.send("q");c.expect_exact("P paste GGUF path")
        c.send("q");c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    assert probes()[0].read_text().splitlines()==["--help"]
    assert probes()[1].read_text().splitlines()[0]=="--help" and "--fit-print" in probes()[1].read_text()
    assert "engine-choice=llama" in prefs.read_text()
    registry=data/"engine-pack/custom"
    installed=list(registry.glob("local-*"))
    assert len(installed)==1 and not list(registry.glob(".discover-*"))
    installed=installed[0]
    manifest=json.loads((installed/"manifest.json").read_text())
    assert manifest["architectures"]==["llama"] and manifest["devices"]==["cpu"]
    assert manifest["max_context"]==65536 and manifest["mtp"] is False
    assert sorted(manifest["files"])==["bin/libfixture.so","bin/libfixture.so.1","bin/llama-fit-params","bin/llama-server"]
    assert not (installed/"bin/libfixture.so").is_symlink()
    for file,want in manifest["files"].items():
        assert hashlib.sha256((installed/file).read_bytes()).hexdigest()==want
    assert not (package/"manifest.json").exists(), "The original engine must remain untouched."
    assert manifest["id"] in cli("/engines").stdout

    # Re-opening the same folder and selected GGUF reuses the same sealed package.
    c=pexpect.spawn(str(exe),[],cwd=name,env=env,encoding="utf-8",timeout=30,dimensions=(26,120))
    try:
        i=c.expect_exact(["P paste GGUF path","Carry > "])
        if i==0:c.send("\n");c.expect_exact("Carry > ")
        c.sendline('/import-engine "'+str(package)+'"')
        c.expect_exact("Run trusted engine help and memory probes")
        c.sendline("y");c.expect_exact("Fit verified. Imported custom:"+manifest["id"])
        c.expect_exact("Carry > ")
        c.sendline("/stop");c.expect(pexpect.EOF)
    finally:c.close(force=True)
    assert len(list(registry.glob("local-*")))==1 and not list(registry.glob(".discover-*"))

    # Malformed memory estimates and out-of-tree dependency links may never be imported.
    broken=work/"bad";create_raw(broken,bad=True)
    external=work/"link";create_raw(external)
    (external/"libfixture.so").unlink()
    (external/"libfixture.so").symlink_to(package/"libfixture.so.1")
    for folder,message in [(broken,"No compatible engine memory fit"),(external,"points outside the selected folder")]:
        c=pexpect.spawn(str(exe),[],cwd=name,env=env,encoding="utf-8",timeout=30,dimensions=(26,120))
        try:
            # An interactive startup may expose the TUI; enter its current selection.
            i=c.expect_exact(["P paste GGUF path","Carry > "])
            if i==0:c.send("\n");c.expect_exact("Carry > ")
            c.sendline('/import-engine "'+str(folder)+'"')
            c.expect_exact("Run trusted engine help and memory probes")
            c.sendline("y");c.expect_exact(message)
            c.expect_exact("Carry > ")
            c.sendline("/stop");c.expect(pexpect.EOF)
        finally:c.close(force=True)
        assert len(list(registry.glob("local-*")))==1 and not list(registry.glob(".discover-*"))
print("PASS: explicit path approval, offline staged probe, metadata evidence, sealed adapter and refused invalid packages.")
