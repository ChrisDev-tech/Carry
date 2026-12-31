"""Start Carry with GUI-like PATH values and check child process inheritance."""
import os
from pathlib import Path
import subprocess
import tempfile

exe = Path(__file__).resolve().parents[1] / 'Carry'
with tempfile.TemporaryDirectory() as directory:
    env = dict(os.environ, CARRY_DATA=directory)
    system = [path for path in ('/usr/sbin', '/sbin') if os.access(path, os.X_OK)]
    for initial in (None, '', '/usr/bin:/bin', '/bin:/usr/sbin:/usr/bin'):
        child_env = dict(env)
        child_env.pop('PATH', None)
        if initial is not None:
            child_env['PATH'] = initial
        pieces = (initial or '/usr/bin:/bin').split(':')
        pieces.extend(path for path in system if path not in pieces)
        result = subprocess.run([exe, '!printenv PATH'], env=child_env, capture_output=True,
                                text=True, timeout=10, check=True)
        assert ':'.join(pieces) in result.stdout, (pieces, result.stdout)
print('PASS: child search path includes existing system directories and keeps precedence.')
