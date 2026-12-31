"""Check CPU thread editing in curses and reset across independent launches."""
import os, tempfile, pexpect
from pathlib import Path
exe=os.environ.get('CARRY_TEST_EXE',str(Path(__file__).resolve().parents[1]/'Carry'))
with tempfile.TemporaryDirectory() as d:
    data=Path(d)/'data'
    (data/'models').mkdir(parents=True)
    (data/'models/fixture.gguf').write_bytes(b'GGUF')
    prefs=data/'carry.settings'
    prefs.write_text('"models/fixture.gguf"\nengine-choice=llama\n')
    env=dict(os.environ,HOME=d,CARRY_DATA=str(data),TERM='xterm')
    for cols in (80,120):
        c=pexpect.spawn(exe,['--config'],env=env,encoding='utf8',dimensions=(24,cols),timeout=10)
        try:
            c.expect_exact('H Settings [Show]')
            c.send('h');c.expect_exact('CPU Threads');c.expect_exact('[Auto]')
            x,y=(41,10) if cols==80 else (3,8)
            c.send(f'\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m')
            c.expect_exact('CPU Threads: 1-')
            c.send('999999\n');c.expect_exact('CPU Threads: choose')
            c.send('n');c.expect_exact('CPU Threads: 1-')
            c.send('1\n\n');c.expect_exact('Carry > ')
            c.sendline('/model');c.expect_exact('H Settings [Show]')
            c.send('h');c.expect_exact('CPU Threads');c.expect_exact('[1]')
            c.send('n');c.expect_exact('CPU Threads: 1-');c.send('a')
            c.expect_exact('Auto]')
            c.send('q');c.expect_exact('Carry > ')
            c.sendline('/model');c.expect_exact('H Settings [Show]')
            c.send('h');c.expect_exact('CPU Threads');c.expect_exact('[1]')
            c.send('q');c.expect_exact('Carry > ')
            c.sendline('/exit');c.expect(pexpect.EOF)
            assert 'threads=' not in prefs.read_text()
        finally:c.close(force=True)
print('PASS: CPU Threads Auto, validation, manual choice, cancellation and reset at 80/120 columns.')
