"""Exercise the output override and AutoFit reset through the actual TUI."""
import os,tempfile,pexpect
from pathlib import Path
exe=Path(__file__).resolve().parents[1]/'Carry'
with tempfile.TemporaryDirectory() as d:
 env=dict(os.environ,CARRY_DATA=d,TERM='xterm')
 def menu(keys):
  c=pexpect.spawn(str(exe),['--config'],env=env,encoding='utf8',dimensions=(24,120),timeout=10)
  try:
   c.expect_exact('H Settings [Show]');c.send('h');c.expect_exact('Output limit')
   c.send('o');c.expect_exact('0 Auto, or 16000..200000 tokens')
   c.send(keys+'\n');c.send('\n');c.expect_exact('Carry > ');c.sendline('/exit');c.expect(pexpect.EOF)
  finally:c.close(force=True)
 menu('64000');assert 'output-cap=64000' in (Path(d)/'carry.settings').read_text()
 menu('0');assert 'output-cap=0' in (Path(d)/'carry.settings').read_text()
print('PASS: actual TUI output 64000 override and 0 auto persisted.')
