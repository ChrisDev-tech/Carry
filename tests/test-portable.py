import os, pexpect, shutil, tempfile
from pathlib import Path

os.environ['TERM']='xterm'
with tempfile.TemporaryDirectory(prefix='USB Test ') as d:
    os.environ['HOME']=d
    p=Path(d)/'Carry'
    shutil.copy(Path(__file__).resolve().parents[1]/'Carry',p)
    data=p.parent/'Carry-data'
    (data/'models').mkdir(parents=True)
    m=data/'models/test demo.gguf'
    # Only the path and magic check are under test. Never load these fixtures.
    m.write_bytes(b'GGUF')
    cfg=data/'carry.settings'
    def start(args=[]):
        proc=pexpect.spawn('/usr/bin/env',[str(p),*args],cwd=d,env=dict(os.environ,CARRY_DATA=str(data)),encoding='utf8',timeout=12)
        if not args:
            proc.expect_exact('H Settings [Show]');proc.send('h');proc.expect_exact('Show Thinking')
            proc.expect_exact('MTP')
            proc.sendline('')
        proc.expect_exact('Carry > ')
        return proc
    c=start()
    assert m.name in c.before
    def send(s):
        c.sendline(s)
        c.expect_exact('Carry > ')
        return c.before
    assert m.name in send(f'/model "{m}"')
    assert '"models/test demo.gguf"' in cfg.read_text()
    original=cfg.read_text()
    assert 'Thinking on' in send('/thinking on')
    assert 'thinking=on' in cfg.read_text()
    assert 'Use' in send('/thinking invalid')
    assert 'thinking=on' in cfg.read_text()
    c.sendline('/stop')
    c.expect(pexpect.EOF)
    c=start()
    assert 'Thinking on' in c.before
    c.sendline('/model')
    c.expect_exact('P paste GGUF path')
    c.send('tq')
    c.expect_exact('Carry > ')
    assert 'thinking=on' in cfg.read_text()
    c.sendline('/model')
    c.expect_exact('P paste GGUF path')
    c.send('T\n')
    c.expect_exact('Carry > ')
    assert 'Thinking off' in c.before and cfg.read_text()==original
    assert 'Thinking on' in send('/thinking')
    assert 'Thinking off' in send('/thinking uit')
    bad=Path(d)/'bad.gguf'
    bad.write_bytes(b'BAD!')
    assert 'Geen leesbaar' in send(str(bad))
    assert 'bestaand' in send('/model /missing/file.gguf')
    assert cfg.read_text()==original
    external=Path(d)/"local example.gguf"
    external.write_bytes(b'GGUF')
    assert external.name in send(str(external))
    assert str(external) in cfg.read_text()
    c.sendline('/stop')
    c.expect(pexpect.EOF)
    c=start()
    assert external.name in c.before
    c.sendline('/model')
    c.expect_exact('H Settings [Show]');c.expect_exact('P paste GGUF path')
    c.send('h');c.expect_exact('Check updates')
    assert all(s not in c.before for s in ['Profiel','CPU-threads','Temperatuur','Batch','Flash Attn','API-poort'])
    assert 'GPU layers' in c.before
    c.send('c49152\ng0\nw0,65\n\n')
    c.expect_exact('Carry > ')
    for setting in ('context=49152','layers=0','warmth=65'):
        assert setting in cfg.read_text()
    c.sendline('/model')
    c.expect_exact('P paste GGUF path')
    c.send('a')
    c.send('p')
    c.expect_exact('Path or name')
    c.sendline(str(m))
    import time; time.sleep(.3)
    c.sendline('')
    c.expect_exact('Carry > ')
    reset=cfg.read_text()
    assert '\n'.join(x for x in reset.splitlines() if not x.startswith(('last-fit=','recent-gguf=')))+'\n'=='\n'.join(x for x in original.splitlines() if not x.startswith('recent-gguf='))+'\n'
    assert 'last-fit=auto 49152 0 65 0' in reset
    assert f'recent-gguf="{external}"' in reset and 'recent-gguf="models/test demo.gguf"' in reset
    c.sendline('/stop')
    c.expect(pexpect.EOF)
    c=start(['--model',str(external)])
    assert str(external) in cfg.read_text()
    c.sendline('/stop')
    c.expect(pexpect.EOF)
    for selection in ('@auto', '"/missing/old-host.gguf"'):
        cfg.write_text(selection+'\nthinking=on\nshow-thinking=on\n')
        c=start()
        assert m.name in c.before and 'Thinking on' in c.before
        assert '"models/test demo.gguf"' in cfg.read_text()
        c.sendline('/stop')
        c.expect(pexpect.EOF)
    cfg.write_text('"" 12233\n')
    c=start()
    assert '127.0.0.1:12233' in c.before
    c.sendline('/stop')
    c.expect(pexpect.EOF)
    c=start(['--model',str(external)])
    c.sendline('/model')
    c.expect_exact('P paste GGUF path')
    c.send('l\n')
    c.expect_exact('Carry > ')
    assert '127.0.0.1:12233' in c.before
    assert cfg.read_text().startswith('"" 12233\n')
    c.sendline('/stop')
    c.expect(pexpect.EOF)
    print('OK')
