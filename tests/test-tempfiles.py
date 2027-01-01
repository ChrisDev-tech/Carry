"""Test actual launcher state separation, model history, cleanup and relocation."""
import os
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def run(exe, env, *args, lines="/stop\n", status=0):
    """Invoke the real CLI without model inference; never depend on the fixture process cwd."""
    result=subprocess.run([exe,*args],input=lines,capture_output=True,text=True,cwd=exe.parent,env=env,timeout=15)
    assert result.returncode==status,(result.stdout,result.stderr)
    return result.stdout+result.stderr

with tempfile.TemporaryDirectory(prefix="Carry portable state ") as tmp:
    home=Path(tmp)
    env=dict(os.environ,HOME=tmp,TERM="xterm")
    for key in ("APPIMAGE","CARRY_DATA","CARRY_EDITION"):
        env.pop(key,None)
    root=home/"original"/"Project Carry"
    root.mkdir(parents=True)
    exe=root/"Carry"
    shutil.copy2(ROOT/"Carry",exe)
    old=root/"Carry-data"
    old.mkdir()
    (old/"carry.settings").write_text('"" 12233\n')
    models=root/"models";models.mkdir()
    a=models/"alpha.gguf";b=models/"beta.gguf"
    a.write_bytes(b"GGUF");b.write_bytes(b"GGUF")
    temp=root.parent/"TempFiles Carry"
    assert "127.0.0.1:1234" in run(exe,env)
    assert temp.is_dir() and not (temp/"carry.settings").exists()
    assert (old/"carry.settings").read_text()=='"" 12233\n'
    run(exe,env,"--model",str(a))
    run(exe,env,"--model",str(b))
    cfg=temp/"carry.settings";saved=cfg.read_text()
    assert str(a) in saved and str(b) in saved
    assert f'recent-gguf="{a}"' in saved and f'recent-gguf="{b}"' in saved
    assert b.name in run(exe,env)
    assert not (temp/"models").exists()
    # Full and CPU share only their outer temporary folder, not preferences.
    cpu=dict(env,CARRY_EDITION="cpu")
    run(exe,cpu,"--model",str(a),lines="/thinking on\n/stop\n")
    assert a.name in run(exe,cpu) and "Thinking on" in run(exe,cpu)
    assert b.name in run(exe,env) and saved==cfg.read_text()
    assert set(root.parent.iterdir())=={root,temp}
    # Copy the project without its temporary folder. No model selection or saved path follows it.
    new=home/"relocated"/"Project Carry"
    new.parent.mkdir()
    shutil.copytree(root,new)
    news=new.parent/"TempFiles Carry"
    assert "127.0.0.1:1234" in run(new/"Carry",env)
    assert news.is_dir() and not (news/"carry.settings").exists()
    # Explicitly copying old state still allows an exact relative rebind, not an old path.
    shutil.copy2(cfg,news/"carry.settings")
    assert b.name in run(new/"Carry",env,lines="/thinking off\n/stop\n")
    rebound=(news/"carry.settings").read_text()
    assert str(new/"models/beta.gguf") in rebound and str(root) not in rebound
    # If the associated local file is absent, do not resurrect it from the old installation.
    shutil.copy2(cfg,news/"carry.settings")
    (new/"models/beta.gguf").unlink()
    unavailable=run(new/"Carry",env,"hello",status=1)
    assert "Saved GGUF is unavailable" in unavailable and "127.0.0.1" not in unavailable
    # AppImage-origin variable uses the actual outer directory, never a mounted root.
    outer=home/"external image";outer.mkdir()
    image_env=dict(env,APPIMAGE=str(outer/"Carry.AppImage"))
    run(exe,image_env,"--model",str(a))
    image_temp=outer/"TempFiles Carry"
    assert str(a) in (image_temp/"carry.settings").read_text()
    # Existing legacy engine assets stay readable, but new imports use permanent storage.
    legacy_engine=temp/"engine-pack"/"candidates"/"legacy-native"
    legacy_engine.mkdir(parents=True)
    (legacy_engine/"placeholder").touch()
    assert "legacy-native" in run(exe,env,"/engines")
    package=home/"custom engine";(package/"bin").mkdir(parents=True)
    files={}
    for name in ("llama-server","llama-fit-params"):
        file=package/"bin"/name
        file.write_text("#!/bin/sh\nexit 0\n");file.chmod(0o700)
        files["bin/"+name]=hashlib.sha256(file.read_bytes()).hexdigest()
    (package/"manifest.json").write_text(json.dumps(dict(schema=1,protocol="carry-llama-v1",id="persistent-v1",
        name="Persistent engine fixture",max_context=32768,devices=["cpu"],architectures=["llama"],files=files)))
    assert "no engine executed or activated" in run(exe,env,"/import-engine "+str(package))
    assert (root/"engine-pack/custom/persistent-v1/manifest.json").exists()
    assert not (temp/"engine-pack/custom").exists() and (legacy_engine/"placeholder").exists()
    # Renaming only the disposable state leaves GGUFs and permanent package stores untouched.
    (root/"engine-pack"/"placeholder").touch()
    reset=temp.with_name("preserved-test-state");temp.rename(reset)
    run(exe,env)
    assert not (temp/"carry.settings").exists() and a.exists() and b.exists()
    assert (root/"engine-pack"/"placeholder").exists()
    assert "persistent-v1" in run(exe,env,"/engines")
    explicit=home/"intentional state"
    run(exe,dict(env,CARRY_DATA=str(explicit)),"--model",str(a))
    assert str(a) in (explicit/"carry.settings").read_text()
    # Cleanup is restricted to stale, recognized launcher files with no active owner.
    runtime=home/"runtime"
    (runtime/"logs").mkdir(parents=True)
    env=dict(env,CARRY_DATA=str(explicit),CARRY_STRATA_ROOT=str(runtime))
    dead=2147483646
    ready=explicit/f"ready-{dead}-42.json"
    ready.write_text(json.dumps(dict(pid=dead,bound_port=8888)))
    active=explicit/f"ready-{dead}-43.json"
    active.write_text(json.dumps(dict(pid=os.getpid(),bound_port=8888)))
    link=explicit/f"ready-{dead}-44.json"
    link.symlink_to(ready)
    fresh=explicit/f"ready-{dead}-45.json"
    fresh.write_bytes(ready.read_bytes())
    scratch=explicit/".nemochonk-abcdef12"
    (scratch/"tokenizer").mkdir(parents=True)
    (scratch/"config.json").write_text(json.dumps(dict(arch="nemochonk",
        exe=str(runtime/"nemochonk-pr10138/build/strata-nemochonk"),tokenizer=str(scratch/"tokenizer"))))
    for member in ("vocab.json","token_type.json","merges.txt","tokenizer.json","chat_template.jinja"):
        (scratch/"tokenizer"/member).touch()
    portable=explicit/"logs"/scratch.name
    shutil.copytree(scratch,portable)
    config=json.loads((portable/"config.json").read_text())
    config["tokenizer"]=str(portable/"tokenizer")
    (portable/"config.json").write_text(json.dumps(config))
    keep=portable.parent/"test.log"
    keep.write_text("unchanged")
    for path in [scratch,ready,active,portable,keep,*scratch.rglob("*"),*portable.rglob("*")]:
        os.utime(path,(1,1))
    assert "Verify changes OFF" in run(exe,env,"/doctor") and ready.exists()
    with (runtime/"logs/active.lock").open("w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        output=run(exe,env,lines="/doctor\n/verify on\n/stop\n")
        assert "expired entries removed 1" in output and "Verify changes ON" in output
        assert not ready.exists() and active.exists() and link.is_symlink() and fresh.exists() and scratch.exists()
        assert portable.exists()
    extra=scratch/"keep.gguf"
    extra.touch()
    os.utime(scratch,(1,1))
    assert "Verify changes ON" in run(exe,env,"/verify") and extra.exists()
    extra.unlink()
    os.utime(scratch,(1,1))
    assert "Verify changes OFF" in run(exe,env,"/verify off")
    assert not scratch.exists() and active.exists() and a.exists()
    assert not portable.exists() and keep.read_text()=="unchanged"
print("PASS: shared temporary root, independent profiles, remembered GGUFs, fresh location, exact rebind and safe reset")
