"""Automatic engine choice, explicit override, and separate tuning per engine."""
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
import pexpect

root = Path(__file__).resolve().parents[1]
exe = os.getenv('CARRY_TEST_EXE', str(root / 'Carry'))
live = '--live' in sys.argv

def gguf(arch, experts):
    def string(s):
        return struct.pack('<Q', len(s)) + s
    return (struct.pack('<4sIQQ', b'GGUF', 3, 0, 2)
            + string(b'general.architecture') + struct.pack('<I', 8) + string(arch)
            + string(arch + b'.expert_count') + struct.pack('<II', 4, experts))

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    data = work / 'TempFiles Carry'
    models = data / 'models'
    models.mkdir(parents=True)
    env = dict(os.environ, TERM='xterm', CARRY_DATA=str(data))
    if live:
        model = str(next((Path.home()/'.lmstudio/models').rglob('*Uncensored-IQ4_XS.gguf')))
    else:
        env['HOME'] = tmp
        model = 'models/renamed.gguf'
        (data / model).write_bytes(gguf(b'qwen4exp', 256))
        (models / 'Qwen4-MoE.gguf').write_bytes(gguf(b'llama', 0))
        (models / 'other.gguf').write_bytes(gguf(b'qwen4exp', 128))
        (models / 'wrong-shape.gguf').write_bytes(gguf(b'qwen4exp', 256))
        runtime = work / 'Applications/Carry-Strata'
        for name in ('serve.sh', 'build/strata'):
            file = runtime / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('#!/bin/sh\nexit 1\n')
            file.chmod(0o700)
        (runtime / 'logs').mkdir()
        (runtime / 'env/bin').mkdir(parents=True)
        (runtime / 'env/bin/python').symlink_to(sys.executable)
        (runtime / 'autofit.py').touch()
        (runtime / 'strata_profile.py').write_text("""import sys
if sys.argv[3].endswith('wrong-shape.gguf'):
    print('-1 0 0 niet ondersteund')
else:
    print(int(sys.argv[4]) or 98304, 2600, 3518)
""")
    profile = data / 'carry.settings'
    profile.write_text(f'"{model}"\nthinking=off\nmtp=on\ncontext=4096\nlayers=0\n')
    def start():
        return pexpect.spawn('/usr/bin/env', [exe], cwd=tmp, encoding='utf8',
                             env=env, timeout=250 if live else 12, dimensions=(26,120))
    c = start()
    try:
        c.expect_exact('H Settings [Show]');c.send('h');c.expect_exact('Expert cache')
        c.send('c8192\n')
        c.expect_exact('Strata context 20096-131072')
        c.send('c20480\ng2600\n\n')
        c.expect_exact('Carry > ')
        settings = profile.read_text()
        assert settings.startswith(f'"{model}"')
        for s in ['engine=strata','mtp=on','context=4096','layers=0','strata-context=20480','strata-cache=2600']:
            assert s in settings, settings
        if live:
            (work/'voorbeeld.txt').write_text('Voorraad: 31 blauwe stoelen.')
            c.sendline('/work Lees voorbeeld.txt met read_text en maak met write_text een bestand aantal.txt met alleen het getal uit die tekst. Antwoord daarna met CARRY_OK.')
        else:
            c.sendline('test')
        c.expect_exact('expertcache 2600')
        c.expect_exact('Carry > ')
        if live:
            assert (work/'aantal.txt').read_text().strip() == '31'
            assert 'CARRY_OK' in c.before and '/ 20480' in c.before, c.before
        else:
            assert 'Strata did not start' in c.before,c.before
        c.sendline('/model')
        c.expect_exact('H Settings [Show]');c.send('h');c.expect_exact('Expert cache')
        c.send('a\n')
        c.expect_exact('Carry > ')
        assert 'strata-context=' not in profile.read_text()
        assert 'strata-cache=' not in profile.read_text()
        c.sendline('/model')
        c.expect_exact('H Settings [Show]');c.send('h');c.expect_exact('Expert cache')
        if not live:
            c.expect_exact('98304')
        c.send('e');c.expect_exact('Select engine');c.send('l\n')
        c.expect_exact('Carry > ')
        assert 'engine-choice=llama' in profile.read_text()
        assert 'engine=llama' in profile.read_text()
        c.sendline('/stop')
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)

    c = start()
    try:
        c.expect_exact('H Settings [Show]');c.send('h');c.expect_exact('GPU layers')
        c.send('l\n')
        c.expect_exact('Carry > ')
        assert profile.read_text().startswith('"" ')
        c.sendline('/model')
        c.expect_exact('P paste GGUF path')
        c.send('le');c.expect_exact('Select engine');c.send('a\n')
        c.expect_exact('Carry > ')
        assert profile.read_text().startswith(f'"{model}"')
        assert 'engine=strata' in profile.read_text()
        if not live:
            for filename in ['Qwen4-MoE.gguf', 'other.gguf', 'wrong-shape.gguf']:
                c.sendline('/model '+str(models / filename))
                c.expect_exact('Carry > ')
                c.sendline('/model')
                c.expect_exact('automatic llama.cpp fallback')
                c.sendline('')
                c.expect_exact('Carry > ')
                assert 'engine=strata' in profile.read_text()
            c.sendline('/model '+str(data / model))
            c.expect_exact('Strata / renamed.gguf')
        if not live:
            # The experimental GGUF only takes the NemoChonk path if the separate backend is installed.
            nemo = models/'nemo.gguf'
            nemo.write_bytes(gguf(b'nemochonk', 512))
            c.sendline('/model '+str(nemo))
            c.expect_exact('Carry > ')
            assert 'Strata / nemo.gguf' not in c.before
            lane = runtime/'nemochonk-pr10138'
            (lane/'build').mkdir(parents=True)
            for path in (lane/'serve-carry.sh', lane/'build/strata-nemochonk'):
                path.write_text('#!/bin/sh\nexit 1\n')
                path.chmod(0o700)
            c.sendline('/model')
            c.expect_exact('automatic llama.cpp fallback')
            c.sendline('')
            c.expect_exact('Carry > ')
            c.sendline('/map '+tmp)
            c.expect_exact('Carry > ')
            c.sendline('/model '+str(data / model))
            c.expect_exact('Strata / renamed.gguf')
            c.expect_exact('Carry > ')
        c.sendline('/stop')
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    if not live:
        (runtime/'serve.sh').write_bytes((root/'tests/strata-fixture.py').read_bytes())
        starts=data/'starts'
        for question,expected in [('recover','XX'),('partial','X'),('partialtool','X'),('repeat','XX')]:
            starts.write_text('')
            result=subprocess.run([exe,question],cwd=tmp,env=env,capture_output=True,text=True,input='y\n',timeout=15)
            assert starts.read_text()==expected, result.stderr
            assert 'illegal memory access' in result.stderr
            assert (result.returncode==0)==(question=='recover'), result.stderr
            if question=='recover':
                assert 'RECOVERED' in result.stdout
            assert (work/'count').read_text()=='X'
    print('OK',exe, 'live' if live else 'fixture')
