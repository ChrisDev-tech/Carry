import os,tempfile,pexpect
from pathlib import Path
try:import pyte
except ImportError:print('SKIP optional pyte');raise SystemExit(0)
exe=Path(__file__).resolve().parents[1]/'Carry'
with tempfile.TemporaryDirectory() as d:
 for rows,cols in [(24,120),(24,80)]:
  c=pexpect.spawn(str(exe),['--config'],env=dict(os.environ,CARRY_DATA=d,TERM='xterm'),encoding='utf8',dimensions=(rows,cols));screen=pyte.Screen(cols,rows);stream=pyte.Stream(screen)
  while True:
   try:stream.feed(c.read_nonblocking(65536,timeout=.3))
   except pexpect.TIMEOUT:break
  out='\n'.join(screen.display);assert all(x in out for x in ['Carry | Model & runtime','H Settings [Show]','AutoFit','B Chat Mode [OFF]','P paste GGUF path','Q back']),out
  assert 'AutoFit' in screen.display[2] and 'B Chat Mode [OFF]' in screen.display[3] and 'H Settings [Show]' in screen.display[4],out
  assert all(x not in out for x in ['Decisions','Check updates','Show Thinking']),out
  c.send('h')
  while True:
   try:stream.feed(c.read_nonblocking(65536,timeout=.3))
   except pexpect.TIMEOUT:break
  out='\n'.join(screen.display);assert all(x in out for x in ['H Settings [Hide]','R Last settings','Engine','Decisions','Check updates','X Verify changes','P paste GGUF path','NO','Q back']),out
  assert 'AutoFit' in screen.display[2] and 'B Chat Mode [OFF]' in screen.display[3] and 'H Settings [Hide]' in screen.display[4],out
  if cols==120:assert 'Thinking' in screen.display[2] and 'Show Thinking' in screen.display[2]
  c.send('q');c.expect(pexpect.EOF)
print('PASS: actual 120/80-column TUI, 3/2 columns and update opt-in.')
