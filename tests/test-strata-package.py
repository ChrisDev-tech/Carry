"""Core AppDir excludes Strata; the optional setup is a separate verified local artifact."""
from pathlib import Path
import hashlib
import os
import runpy
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
def sha(path):
    """Hash a small local fixture file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()

with tempfile.TemporaryDirectory(prefix="Carry modular package ") as tmp:
    folder=Path(tmp);project=folder/"Project Carry";project.mkdir()
    for name in ("Makefile","packaging","src","engines","native","Carry-start.txt","Carry-Manual.txt"):
        source=ROOT/name;dest=project/name
        if source.is_dir():shutil.copytree(source,dest)
        else:shutil.copy2(source,dest)
    tools=folder/"tools";tools.mkdir()
    def mock(name,body):
        """Create a harmless fixture executable used only by the packaging test."""
        p=tools/name;p.write_text("#!/bin/bash\nset -euo pipefail\n"+body);p.chmod(0o700)
    # A real ordinary ELF keeps the actual dependency collection path exercised.
    mock("make",'[[ $1 == -C ]]\ncp /usr/bin/env "$2/Carry"\n')
    mock("patchelf","exit 0\n")
    mock("strip","exit 0\n")
    revision=runpy.run_path(str(ROOT/"packaging/strata/install.py"))["REV"]
    mock("git",f'printf "%s\\n" "{revision}"\n')
    runtime=project/"runtime";runtime.mkdir()
    for name in ("llama-server","llama-fit-params"):
        shutil.copy2("/usr/bin/env",runtime/name)
    env=dict(os.environ,PATH=str(tools)+os.pathsep+os.environ.get("PATH",""),
             CARRY_STRATA_BUILD=str(folder/"not installed"),CARRY_ENGINE_CANDIDATE="")
    env.pop("CARRY_CPU_RUNTIME",None)
    def run(script,*args,ok=True,**overrides):
        """Run the actual packaging shell entry point with only local fixture dependencies."""
        result=subprocess.run(["bash",str(project/"packaging"/script),*map(str,args)],
                              cwd=folder,env=dict(env,**overrides),capture_output=True,text=True,timeout=30)
        assert (result.returncode==0)==ok,(result.stdout,result.stderr)
        return result

    # A broken Strata install cannot break the universal AppDir.
    for edition in ("full","cpu"):
        app=folder/f"{edition}.AppDir"
        run("build-appdir.sh",app,CARRY_EDITION=edition)
        assert (app/"carry-edition").read_text().strip()==edition
        assert (app/"runtime/llama-server").is_file()
        assert not (app/"strata").exists() and not (app/"Carry-Strata").exists()
        assert not list(app.rglob("strata_profile.py")) and not list(app.rglob("install-autofit.sh"))

    # No accidental copying of an already mixed runtime directory.
    (runtime/"strata").write_text("strata payload")
    run("build-appdir.sh",folder/"mixed.AppDir",ok=False,CARRY_EDITION="full")
    assert (runtime/"strata").read_text()=="strata payload"
    (runtime/"strata").unlink()

    # Build a versioned external setup from a harmless compiled ELF fixture.
    # This proves staging, layout/checksum and preserve-on-conflict; it is not CUDA qualification.
    external=folder/"local strata"
    binary=external/"build/strata";binary.parent.mkdir(parents=True)
    shutil.copy2("/usr/bin/env",binary);before=sha(binary)
    (external/"build/CMakeCache.txt").write_text("CMAKE_CUDA_ARCHITECTURES:STRING=75\n")
    src=external/"src"
    for name in ("LICENSE","notices/demo.txt","engine/third_party/strata-gguf-py/LICENSE",
                 "engine/third_party/strata-gguf-py/NOTICE.md","engine/third_party/strata-gguf-py/converter/LICENSE"):
        file=src/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text("fixture license\n")
    setup=folder/"Carry-Strata-setup"
    run("bundle-strata.sh",setup,CARRY_STRATA_BUILD=str(external),PATCHELF=str(tools/"patchelf"))
    assert sha(binary)==before
    assert (setup/"setup-version").read_text().split()==["carry-strata-v1",revision]
    assert (setup/"strata").is_file() and (setup/"install.py").is_file()
    assert (setup/"nemochonk/install-autofit.sh").is_file() and (setup/"nemochonk/serve-autofit.sh").is_file()
    assert (setup/"licenses/LICENSE").is_file()
    assert subprocess.run(["sha256sum","-c","setup.sha256"],cwd=setup,capture_output=True).returncode==0
    receipt=sha(setup/"setup.sha256")
    run("bundle-strata.sh",setup,ok=False,CARRY_STRATA_BUILD=str(external))
    assert sha(setup/"setup.sha256")==receipt
    run("bundle-strata.sh",folder/"full.AppDir"/"Carry-Strata-setup",ok=False,CARRY_STRATA_BUILD=str(external))
    assert not (folder/"full.AppDir"/"Carry-Strata-setup").exists()
print("PASS: core AppDir builds independently, mixed runtime refused, detached checksum setup and preservation.")
