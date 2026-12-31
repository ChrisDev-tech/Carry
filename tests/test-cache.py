"""Only intact, inactive per-model entries can be removed."""
from pathlib import Path
import fcntl
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import strata_profile as profiles

with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)/'TempFiles Carry'
    cache = profiles.folder(base)
    source = Path(tmp)/'model met spaties.gguf'
    source.write_bytes(b'GGUF')
    def entry(key):
        path = cache/key
        path.mkdir()
        (path/'index').write_bytes(b'index')
        info = dict(key=key, owner=profiles.VERSION, source=profiles.identity(source),
                    files=profiles.items(path))
        (path/'manifest.json').write_text(json.dumps(info))
        return path
    def remove(path):
        result = subprocess.run([sys.executable, profiles.__file__, 'remove', base, path.name],
                                capture_output=True, text=True)
        return result.returncode == 0 and result.stdout == 'OK\n'
    a,b = entry('a'*64),entry('b'*64)
    fd = os.open(a,os.O_RDONLY|os.O_DIRECTORY)
    try:
        fcntl.flock(fd,fcntl.LOCK_SH)
        assert not remove(a) and a.exists()
        assert remove(b) and not b.exists()
    finally:
        os.close(fd)
    for name in ['persoonlijk.txt','model.GGUF','koppeling']:
        file = a/name
        if name == 'koppeling':
            file.symlink_to(source)
        else:
            file.write_bytes(b'test')
        assert not remove(a) and file.exists()
        file.unlink()
    assert remove(a) and not a.exists()
    assert source.read_bytes()==b'GGUF'
    print('OK')
