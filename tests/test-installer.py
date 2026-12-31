"""Offline checks for the optional, pinned Strata installation."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('setup_strata', root/'packaging/strata/install.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
entries = json.loads((setup.HERE/'wheels.json').read_text())
for version in (311, 312, 313, 314):
    selected = [w for w in entries if version in w['python']]
    assert len(selected) == 18
    assert len({w['url'] for w in selected}) == 18
    for w in selected:
        assert len(bytes.fromhex(w['sha256'])) == 32
        assert w['url'].startswith('https://files.pythonhosted.org/') and w['url'].endswith('.whl')

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    url = 'https://files.pythonhosted.org/demo.whl'
    payload = b'test data'
    entry = dict(url=url, size=len(payload), sha256=hashlib.sha256(payload).hexdigest())
    for received in (payload, b'test datb', payload[:-1], payload + b'!'):
        response = io.BytesIO(received)
        response.url = url
        with tempfile.TemporaryDirectory(dir=folder) as cache, patch.object(setup.urllib.request, 'urlopen', return_value=response):
            try:
                downloaded = setup.download(entry, Path(cache))
            except ValueError:
                assert received != payload
            else:
                assert received == payload == downloaded.read_bytes()

    # Offline installation reads only the named cache, verifies the same pins,
    # and never falls back to urllib, including for missing/corrupt files.
    offline = folder/'offline cache'
    offline.mkdir()
    with patch.object(setup.urllib.request, 'urlopen', side_effect=AssertionError('network forbidden')) as online:
        for received in (payload, b'test datb', payload[:-1], payload + b'!', None):
            source = offline/'demo.whl'
            if received is None:
                source.unlink()
            else:
                source.write_bytes(received)
            with tempfile.TemporaryDirectory(dir=folder) as cache:
                try:
                    downloaded = setup.download(entry, Path(cache), offline)
                except ValueError:
                    assert received != payload
                else:
                    assert received == payload == downloaded.read_bytes()
        online.assert_not_called()

    # Cache preparation is an explicit, separate artifact-only operation. No
    # GPU preflight or runtime installation is needed on the connected machine.
    transfer = folder/'transfer'
    def fixture_download(item, destination):
        file = destination/item['url'].rsplit('/',1)[1]
        file.write_text('fixture')
        return file
    with patch.object(setup, 'download', side_effect=fixture_download) as fetch, \
         patch.object(setup, 'install', side_effect=AssertionError('no install')) as installer, \
         patch.object(setup, 'preflight', side_effect=AssertionError('no hardware probe')), \
         patch.object(sys, 'argv',['install.py','--prepare-cache',str(transfer),'--python-version','313']):
        setup.main()
        assert fetch.call_count==19 and len(list(transfer.iterdir()))==19
        installer.assert_not_called()

    # A portable destination is selected explicitly; no global installation or
    # network is attempted by the fixture when an offline cache is supplied.
    portable = folder/'portable'/'Carry-Strata'
    def fixture_install(dest, cache, wheels, offline_cache):
        assert offline_cache==transfer and len(wheels)==18
        (dest/'complete').write_text(setup.REV+'\n')
        (dest/'runtime-protocol').write_text('carry-strata-v1\n')
    with patch.object(setup, 'preflight', return_value=313), \
         patch.object(setup, 'install', side_effect=fixture_install) as installer, \
         patch.object(setup.urllib.request,'urlopen',side_effect=AssertionError('network forbidden')), \
         patch.object(sys,'argv',['install.py','--install','--offline-cache',str(transfer),'--target',str(portable)]):
        setup.main()
        installer.assert_called_once()
        assert (portable/'complete').read_text().strip()==setup.REV

    target = folder/'runtime'
    with patch.object(setup, 'TARGET', target), patch.object(setup, 'preflight', return_value=313) as check, \
         patch.object(setup, 'install', side_effect=ValueError('bad checksum')) as install, \
         patch.object(sys, 'argv', ['install.py', '--install']):
        try:
            setup.main()
        except ValueError as exc:
            assert str(exc) == 'bad checksum'
        else:
            raise AssertionError('Incomplete installation accepted')
        assert not target.exists() and not list(folder.glob('.install-*'))
        for name in ('complete','env/bin/python','serve.sh','build/strata','strata_profile.py','autofit.py'):
            (target/name).parent.mkdir(exist_ok=True, parents=True)
            (target/name).touch()
        setup.main()
        check.assert_called_once()
        install.assert_called_once()

    # Simulate the app's installer when explicitly requested, without touching the network.
    import os, shutil
    exe = folder/'Carry'
    shutil.copy(root/'Carry', exe)
    assets = folder/'strata'
    assets.mkdir()
    (assets/'install.py').write_text("""from pathlib import Path
base = Path.home()/'.local/share/Carry/strata-cu124-sm75-v1'
base.mkdir(parents=True,exist_ok=False)
for name in ('complete','env/bin/python','serve.sh','build/strata','strata_profile.py','autofit.py'):
    (base/name).parent.mkdir(exist_ok=True, parents=True)
    (base/name).touch(mode=0o700)
""")
    for run in (1, 2):
        result = subprocess.run([exe, '--install-strata'], cwd=tmp, capture_output=True,
                                env=dict(os.environ, HOME=tmp), text=True, check=True)
        if run == 2:
            assert 'Geen download nodig' in result.stdout
print('OK')
