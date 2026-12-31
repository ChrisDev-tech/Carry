"""Test exact artifact promotion/ZIP identity and AppRun launcher routing with local fixtures."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]

def sha(path):
    """Hash a small local test artifact."""
    return hashlib.sha256(path.read_bytes()).hexdigest()

with tempfile.TemporaryDirectory(prefix='Carry package test ') as folder:
    project = Path(folder)/'Project Carry'
    packaging = project/'packaging'
    packaging.mkdir(parents=True)
    for name in ('build-release.sh','publish-release.sh','build-download.sh','verify-image.sh','START-HIER.txt','AppRun'):
        shutil.copy(root/'packaging'/name, packaging/name)
    shutil.copy(root/'Carry-start.txt', project/'Carry-start.txt')
    shutil.copy(root/'Carry-Manual.txt', project/'Carry-Manual.txt')
    (project/'Carry-demo').mkdir()
    shutil.copy(root/'Carry-demo/voorraad.txt',project/'Carry-demo/voorraad.txt')
    stale = project/'dist/Carry-x86_64.AppImage'
    stale.parent.mkdir()
    stale.write_bytes(b'old default, never package'); stale.chmod(0o700)
    original = stale.read_bytes()

    def run(script,*args,ok=True):
        """Invoke a packaging entry point; check expected success without hiding stderr."""
        result = subprocess.run(['bash', str(packaging/script), *map(str,args)],
                                cwd=folder,capture_output=True,text=True,timeout=20)
        assert (result.returncode == 0) == ok, (result.args,result.stdout,result.stderr)
        return result

    # Both names preserve spaces and contain the explicitly chosen tested image.
    for name in ('Carry','Carry CPU only'):
        candidate = project/'candidate test'/f'{name}.AppImage'
        candidate.parent.mkdir(exist_ok=True)
        edition='full' if name=='Carry' else 'cpu'
        # Type-2 stand-in exercises the marker-extraction contract, not image execution.
        fixture=f'#!/bin/sh\n[ "$1" = --appimage-extract ] && [ "$2" = carry-edition ] || exit 2\nmkdir -p squashfs-root\nprintf "%s\\n" "{edition}" > squashfs-root/carry-edition\n'
        candidate.write_text(fixture);candidate.chmod(0o755)
        digest = sha(candidate)
        run('publish-release.sh', candidate,'0'*64,ok=False)
        run('build-download.sh',candidate,'0'*64,ok=False)
        run('publish-release.sh', candidate,digest)
        dest = project/'dist'/candidate.name
        assert dest.read_bytes() == candidate.read_bytes()
        run('build-download.sh',candidate,digest)
        archive = project/'dist/downloads'/f'{name}.zip'
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            assert z.read(f'{name}/Carry-Manual.txt') == (root/'Carry-Manual.txt').read_bytes()
            assert hashlib.sha256(z.read(f'{name}/{name}.AppImage')).hexdigest() == digest
            assert not any('Carry-x86_64.AppImage' in n for n in z.namelist())
        assert (archive.with_suffix('.zip.sha256')).read_text().split()[0] == sha(archive)
        run('build-download.sh',candidate,digest,ok=False)
        candidate.write_text(fixture+'# new tested candidate\n')
        run('publish-release.sh',candidate,sha(candidate),ok=False)
        assert sha(dest) == digest
        run('publish-release.sh',candidate,sha(candidate),'--replace')
        assert dest.read_bytes() == candidate.read_bytes()
        assert any(sha(p)==digest for p in (project/'dist/archive').glob(f'*/{name}.AppImage'))
    assert stale.read_bytes()==original
    run('build-download.sh',stale,sha(stale),ok=False)
    wrong = project/'candidate test/Carry.AppImage'
    wrong.write_text(fixture) # fixture is CPU; filename is full
    run('publish-release.sh',wrong,sha(wrong),'--replace',ok=False)
    run('build-download.sh',wrong,sha(wrong),ok=False)

    # The build wrapper stages exact names in unique candidate directories,
    # neither silently promoting nor automatically downloading a Type 2 runtime.
    (packaging/'build-appdir.sh').write_text('#!/bin/sh\nmkdir -p "$1"\nprintf "%s\\n" "$CARRY_EDITION" > "$1/carry-edition"\n')
    tool=Path(folder)/'fake appimagetool'
    tool.write_text('''#!/bin/bash
set -euo pipefail
[[ $ARCH == x86_64 && $1 == --no-appstream && $2 == --runtime-file && -f $3 ]]
edition=$(cat "$4/carry-edition")
printf '#!/bin/sh\nmkdir -p squashfs-root\necho %s > squashfs-root/carry-edition\n' "$edition" > "$5"
''')
    tool.chmod(0o755)
    type2=Path(folder)/'local runtime';type2.touch()
    stable={p.name:sha(p) for p in (project/'dist').glob('*.AppImage')}
    for edition,name in (('full','Carry'),('cpu','Carry CPU only')):
        result=run('build-release.sh',edition,tool,type2)
        images=list((project/'dist/candidates').glob(f'*/{name}.AppImage'))
        assert len(images)==1 and (images[0].parent/f'{name}.AppImage.sha256').read_text().split()[0]==sha(images[0])
        assert {p.name:sha(p) for p in (project/'dist').glob('*.AppImage')}==stable
    assert stale.read_bytes()==original

    # The updater may group both editions in one batch; never overwrite existing outputs.
    batch = project/'dist/candidates/20261225T123456Z-pair.abc_1234'
    batch.mkdir()
    batch_env=dict(os.environ,CARRY_BUILD_BATCH=str(batch))
    for edition,name in (('full','Carry'),('cpu','Carry CPU only')):
        result=subprocess.run(['bash',str(packaging/'build-release.sh'),edition,str(tool),str(type2)],
                              cwd=folder,env=batch_env,capture_output=True,text=True,timeout=20)
        assert result.returncode==0,(result.stdout,result.stderr)
        assert (batch/(name+'.AppImage')).is_file()
    duplicate=subprocess.run(['bash',str(packaging/'build-release.sh'),'full',str(tool),str(type2)],
                             cwd=folder,env=batch_env,capture_output=True,text=True,timeout=20)
    assert duplicate.returncode!=0 and 'already exists' in duplicate.stderr

    # Real AppRun launch with harmless ELF fixture printing only the environment;
    # neither FUSE, GUI, model, nor GPU is required.
    outer=Path(folder)/'outer data'
    outer.mkdir()
    appdir=Path(folder)/'Stage.AppDir'
    appdir.mkdir()
    (appdir/'runtime').mkdir()
    shutil.copy('/usr/bin/env',appdir/'Carry')
    shutil.copy('/usr/bin/env',appdir/'runtime/llama-server')
    shutil.copy(packaging/'AppRun',appdir/'AppRun')
    old=outer/'Carry-data';old.mkdir()
    (old/'carry.settings').write_text('"" 12233\n')
    env=dict(os.environ,APPIMAGE=str(outer/'renamed.AppImage'))
    for key in ('CARRY_DATA','CARRY_EDITION','DISPLAY','WAYLAND_DISPLAY'):
        env.pop(key,None)
    def app_run(edition, **overrides):
        """Return AppRun's exported edition/data choices from the real launcher."""
        (appdir/'carry-edition').write_text(edition+'\n')
        out=subprocess.check_output(['sh',str(appdir/'AppRun')],env=dict(env,**overrides),text=True,timeout=5)
        return dict(line.split('=',1) for line in out.splitlines() if '=' in line)
    out=app_run('full')
    temp=outer/'TempFiles Carry'
    assert out['CARRY_EDITION']=='full'
    assert out['CARRY_DATA']==str(temp)
    assert temp.is_dir() and not (temp/'carry.settings').exists()
    assert (old/'carry.settings').read_text()=='"" 12233\n'
    previous=outer/'Carry-vNext-data';previous.mkdir()
    (previous/'carry.settings').write_text('"" 12234\n')
    out=app_run('cpu')
    assert out['CARRY_EDITION']=='cpu'
    assert out['CARRY_DATA']==str(temp/'cpu')
    assert (temp/'cpu').is_dir() and not (temp/'cpu/carry.settings').exists()
    assert (previous/'carry.settings').read_text()=='"" 12234\n'
    assert app_run('cpu',CARRY_DATA=str(outer/'explicit'))['CARRY_DATA']==str(outer/'explicit')

print('OK: exact image SHA and ZIP contents, stable names, backup-on-replace, AppRun editions and isolated temporary state')
