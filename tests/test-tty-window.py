"""Desktop TTY routing: exact approval, attachment gate, human-only auth, and owned status/close."""
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import pexpect

ROOT=Path(__file__).resolve().parents[1]
actions=[]
requests=[]
class Mock(http.server.BaseHTTPRequestHandler):
    """Emit one proposed action then a completion; inspect the real model history."""
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"fixture"}]}')
    def do_POST(self):
        requests.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        self.send_response(200);self.end_headers()
        if actions:
            tool,args=actions.pop(0)
            delta={"tool_calls":[{"index":0,"id":"one","function":{"name":tool,"arguments":json.dumps(args)}}]}
        else:delta={"content":"DONE"}
        self.wfile.write(("data: "+json.dumps({"choices":[{"delta":delta}]})+"\n\ndata: [DONE]\n\n").encode())

with tempfile.TemporaryDirectory() as d:
    p=Path(d);exe=p/"Carry";shutil.copy(ROOT/"Carry",exe)
    data=p/"data";data.mkdir();bin=p/"bin";bin.mkdir();log=p/"events.jsonl"
    tmux=bin/"tmux"
    tmux.write_text(r"""#!/usr/bin/python3
import json,os,sys
from pathlib import Path
a=sys.argv[1:];directory=Path(a[1]).parent
with open(os.environ["CARRY_FIXTURE_LOG"],"a") as f:f.write(json.dumps(["tmux",*a])+"\n")
if a[2]=="-f":
 cmd=a[4];state=directory/"state"
 if cmd=="new-session":
  spec=Path(a[-1]);info=json.loads(spec.read_text())
  with open(os.environ["CARRY_FIXTURE_LOG"],"a") as f:f.write(json.dumps(["spec",info,(directory/"tmux.conf").read_text()])+"\n")
  state.write_text(a[a.index("-s")+1]);print("%1")
 elif cmd=="display-message":print("0 -1")
 elif cmd=="kill-session":state.unlink(missing_ok=True)
 elif cmd=="has-session":sys.exit(0 if state.exists() else 1)
 elif cmd=="kill-server":state.unlink(missing_ok=True)
 else:sys.exit(2)
else:
 if a[2]=="set-option":
  assert a[3:]==["-w","-t","%1","remain-on-exit","off"]
 else:
  assert a[2]=="display-message" and a[-1]=="#{session_attached}"
  print("1" if Path(os.environ["CARRY_TEST_ATTACHED"]).exists() else "0")
""")
    terminal=bin/"x-terminal-emulator"
    terminal.write_text(r"""#!/usr/bin/python3
import json,os,sys,time
with open(os.environ["CARRY_FIXTURE_LOG"],"a") as f:f.write(json.dumps(["terminal",*sys.argv[1:]])+"\n")
time.sleep(300)
""")
    sudo=bin/"sudo"
    sudo.write_text(r"""#!/usr/bin/python3
import getpass,os,sys
from pathlib import Path
assert os.isatty(0) and os.isatty(2)
Path(os.environ["CARRY_TEST_STARTED"]).touch()
assert sys.argv[1:]==["fixture-only"]
secret=getpass.getpass("[fixture] Password: ")
if secret=="fake-only-test-secret":
 print("FIXTURE_PRIVATE_OUTPUT")
 sys.exit(0)
sys.exit(1)
""")
    for f in (tmux,terminal,sudo):f.chmod(0o700)
    env=dict(os.environ,DISPLAY=":fixture",HOME=d,CARRY_DATA=str(data),TERM="xterm",
             PATH=str(bin)+os.pathsep+os.environ.get("PATH",""),
             CARRY_FIXTURE_LOG=str(log),CARRY_TEST_ATTACHED=str(p/"attached"),
             CARRY_TEST_STARTED=str(p/"started"))
    env.pop("WAYLAND_DISPLAY",None)
    with http.server.HTTPServer(("127.0.0.1",0),Mock) as srv:
        (data/"carry.settings").write_text(f'"" {srv.server_port}\ndecisions=0\n')
        worker=threading.Thread(target=srv.serve_forever,daemon=True);worker.start()
        c=pexpect.spawn(str(exe),cwd=d,env=env,encoding="utf8",timeout=15,dimensions=(26,120))
        try:
            c.expect_exact(f"Local API at 127.0.0.1:{srv.server_port}");c.sendline("");c.expect_exact("Carry > ")
            def propose(tool,args,approve=None,scope="/work"):
                """Send an actual terminal task and return the observed tool result."""
                actions.append((tool,args));c.sendline(scope+" fixture")
                if approve is not None:
                    c.expect_exact("Proceed [y/N]: ");c.sendline(approve)
                c.expect_exact("Carry > ")
                return json.loads(requests[-1]["messages"][-1]["content"])["data"]
            cmd="sudo fixture-only"
            assert "Denied" in propose("tty",{"command":cmd},scope="/read")
            assert "Declined" in propose("shell",{"command":cmd},"n")
            assert not log.exists()
            opened=propose("shell",{"command":cmd},"y")
            key=re.search(r"carry-window-\d+-\d+",opened).group()
            assert "launched (terminal)" in opened and "no model capture or input" in opened
            assert "Password:" not in c.before
            until=time.monotonic()+2
            while "terminal" not in log.read_text() and time.monotonic()<until:time.sleep(.02)
            events=[json.loads(line) for line in log.read_text().splitlines()]
            spec=next(x for x in events if x[0]=="spec")
            assert spec[1]["private_tty"] is True
            assert spec[1]["argv"]==["/bin/bash","--noprofile","--norc","-c",cmd]
            assert "fg=green,bg=black" in spec[2]
            assert "set -g status off" in spec[2] and "set -g set-titles on" in spec[2]
            assert any(x[0]=="terminal" and "attach-session" in x and "-r" not in x for x in events)
            assert "awaiting attachment, authentication or human input" in propose("window_status",{"id":key})
            before=len(log.read_text().splitlines())
            assert "Denied" in propose("window_capture",{"id":key})
            assert "Denied" in propose("window_send",{"id":key,"line":"next"})
            assert len(log.read_text().splitlines())==before
            # Actual helper waits for an attached pseudo-terminal, then the fixture owns password entry.
            header=(ROOT/"src/windows.hpp").read_text()
            helper=header.split('helper<<R"py(',1)[1].split(')py"',1)[0]
            script=p/"helper.py";script.write_text(helper)
            manifest=p/"private.json";manifest.write_text(json.dumps(spec[1]))
            env2=dict(env,TMUX_PANE="%1",BASH_ENV=str(p/"bashenv"))
            (p/"bashenv").write_text("touch should-not-exist\n")
            (p/".bashrc").write_text("PS1='parrot-fixture$ '\n")
            auth=pexpect.spawn(sys.executable,["-I","-B",str(script),str(manifest)],cwd=d,env=env2,encoding="utf8",timeout=5)
            try:
                time.sleep(.35);assert not (p/"started").exists()
                (p/"attached").touch()
                auth.expect_exact("[fixture] Password: ");assert not auth.getecho()
                auth.sendline("fake-only-test-secret");auth.expect_exact("FIXTURE_PRIVATE_OUTPUT")
                assert "fake-only-test-secret" not in auth.before
                auth.expect_exact("Command finished (exit code 0)")
                auth.expect_exact("parrot-fixture$ ")
                receipt=Path(str(manifest)+".exit")
                assert receipt.read_text()=="0\n" and receipt.stat().st_mode & 0o777==0o600
                # A normal human Bash session is usable, while its status is not the approved command's.
                auth.sendline("printf 'HUMAN_SHELL_OK\\n'")
                auth.expect_exact("\rHUMAN_SHELL_OK\r\n")
                auth.expect_exact("parrot-fixture$ ")
                auth.sendline("exit 7")
                auth.expect(pexpect.EOF);auth.close();assert auth.exitstatus==7
                assert receipt.read_text()=="0\n"
            finally:
                if auth.isalive():auth.close(force=True)
            # A failed command keeps its own nonzero result even when the user shell exits normally.
            failed=p/"failed.json";failed.write_text(json.dumps(spec[1]))
            auth=pexpect.spawn(sys.executable,["-I","-B",str(script),str(failed)],cwd=d,env=env2,encoding="utf8",timeout=5)
            try:
                auth.expect_exact("[fixture] Password: ");assert not auth.getecho()
                auth.sendline("incorrect-fixture-secret")
                auth.expect_exact("Command finished (exit code 1)")
                auth.expect_exact("parrot-fixture$ ")
                auth.sendline("exit 0");auth.expect(pexpect.EOF);auth.close();assert auth.exitstatus==0
                assert Path(str(failed)+".exit").read_text()=="1\n"
            finally:
                if auth.isalive():auth.close(force=True)
            assert (p/"started").exists() and not (p/"should-not-exist").exists()
            # Exercise the actual Carry-owned status receipt and ensure model observation remains denied.
            actual_manifest=Path(next(x[-1] for x in events if x[0]=="tmux" and "new-session" in x))
            Path(str(actual_manifest)+".exit").write_text(receipt.read_text())
            assert "Approved command exited (code 0)" in propose("window_status",{"id":key})
            assert "Denied" in propose("window_capture",{"id":key})
            assert "Denied" in propose("window_send",{"id":key,"line":"next"})
            assert "fake-only-test-secret" not in json.dumps(requests) and "FIXTURE_PRIVATE_OUTPUT" not in json.dumps(requests)
            assert "Declined" in propose("window_close",{"id":key},"n")
            assert "not independently verified" in propose("window_close",{"id":key},"y")
            c.sendline("/tty-window sudo fixture-only");c.expect_exact("launched (terminal)");c.expect_exact("Carry > ")
            c.sendline("/exit");c.expect(pexpect.EOF)
            for f in data.iterdir():
                if f.is_file():assert "fake-only-test-secret" not in f.read_text(errors="replace")
        finally:
            if c.isalive():c.close(force=True)
            srv.shutdown();worker.join()
print("PASS: human-only green TTY, normal Bash after the command, distinct exit receipt, private authentication, scoped status/close; no real sudo escalation.")
