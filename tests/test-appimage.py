"""Portable shared temporary directory and clean relocation for exact named images."""
import os
import pexpect
import shutil
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env = dict(os.environ, TERM='xterm')
env.pop('CARRY_DATA', None)
env.pop('CARRY_EDITION', None)
variants = (
    ('full', 'Carry.AppImage', 'Carry-data', 'CARRY_TEST_APPIMAGE_FULL'),
    ('forced', 'Carry.AppImage', 'Carry-vNext-data', 'CARRY_TEST_APPIMAGE_FULL'),
    ('cpu', 'Carry CPU only.AppImage', 'Carry-vNext-data', 'CARRY_TEST_APPIMAGE_CPU'),
)
for edition, name, old_name, variable in variants:
    source = Path(os.environ.get(variable, str(root/'dist'/name))).resolve()
    if not source.is_file():
        if variable in os.environ:
            raise AssertionError(f'Explicit test image does not exist: {source}')
        if edition!='cpu':print(f'{name} missing; this edition was not built')
        continue
    with tempfile.TemporaryDirectory() as tmp:
        env['HOME'] = tmp
        app = Path(tmp)/'Draagbare test'/name
        app.parent.mkdir()
        shutil.copy2(source, app)
        old = app.parent/old_name
        old.mkdir()
        prefs = old/'carry.settings'
        prefs.write_text('"" 12233\nthinking=off\n')
        temp = app.parent/'TempFiles Carry'
        data = temp/'cpu' if edition!='full' else temp
        def check(image, port):
            """Prove the displayed Local API port comes only from the active portable settings."""
            child = pexpect.spawn('/usr/bin/env', [str(image)]+(['--cpu-only'] if edition=='forced' else []), cwd=tmp, env=env, encoding='utf8', timeout=12)
            try:
                child.expect_exact('127.0.0.1:'+str(port))
                child.send('q')
                child.expect(pexpect.EOF)
            finally:
                child.close(force=True)
        check(app, 1234)
        assert not (data/'carry.settings').exists()
        assert set(app.parent.iterdir()) == {app, old, temp}
        (data/'carry.settings').write_text('"" 12331\n')
        check(app, 12331)
        assert '12233' in prefs.read_text()
        # The app alone carries no stale settings, even if its old copy is still present.
        fresh = Path(tmp)/'Fresh test'/name
        fresh.parent.mkdir()
        shutil.copy2(source, fresh)
        check(fresh, 1234)
        assert set(fresh.parent.iterdir()) == {fresh, fresh.parent/'TempFiles Carry'}
        assert not (Path(tmp)/'TempFiles Carry').exists()
        assert '12331' in (data/'carry.settings').read_text()
        print(f'OK {name} mode {edition}')
