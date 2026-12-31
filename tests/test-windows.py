"""Exercise external-window tools with exact argv, mock tmux, and a real harmless process."""
import http.server
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import threading
import time
import pexpect

EXE = pathlib.Path(__file__).resolve().parents[1] / "Carry"
actions, received = [], []

class Mock(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"fixture"}]}')
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["content-length"])))
        received.append(request)
        self.send_response(200)
        self.end_headers()
        if actions:
            name, args = actions.pop(0)
            delta = {"tool_calls":[{"index":0,"id":"tool1","type":"function",
                        "function":{"name":name,"arguments":json.dumps(args)}}]}
        else:
            delta = {"content":"DONE"}
        self.wfile.write(("data: "+json.dumps({"choices":[{"delta":delta}]})+"\n\ndata: [DONE]\n\n").encode())

with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d)
    shutil.copy(EXE, p/"Carry")
    (p/"Carry-data").mkdir()
    server = http.server.HTTPServer(("127.0.0.1",0), Mock)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    (p/"Carry-data/carry.settings").write_text(f'"" {server.server_port}\ndecisions=0\n')
    fixtures=p/"fixture-bin";fixtures.mkdir()
    log=p/"commands.jsonl"; screen=p/"screen.txt"; screen.write_text("READY: UNTRUSTED DATA")
    tmux=fixtures/"tmux"
    tmux.write_text("""#!/usr/bin/python3
import json,os,sys
from pathlib import Path
a=sys.argv[1:]
assert a[:1]==["-S"]
directory=Path(a[1]).parent
assert directory.name.startswith("carry-windows-")
assert directory.stat().st_mode & 0o077 == 0
with open(os.environ["WINDOW_TEST_LOG"],"a") as f: f.write(json.dumps(["tmux",*a])+"\\n")
assert a[2]=="-f"
cmd=a[4]; state=directory/"mock-state"
if cmd=="new-session":
    assert a[a.index("--")+1:a.index("--")+4]==["/usr/bin/python3","-I","-B"]
    spec=Path(a[-1]);assert spec.stat().st_mode & 0o077 == 0
    data=json.loads(spec.read_text())
    with open(os.environ["WINDOW_TEST_LOG"],"a") as f:f.write(json.dumps(["manifest",data])+"\\n")
    spec.unlink()
    state.write_text(a[a.index("-s")+1])
    print("%1")
elif cmd=="display-message":
    assert "-t" in a and a[a.index("-t")+1]=="%1"
    if not state.exists():sys.exit(1)
    print("0")
elif cmd=="capture-pane":
    assert a[a.index("-t")+1]=="%1" and a[a.index("-S",5)+1]=="-80"
    if not state.exists():sys.exit(1)
    print(Path(os.environ["WINDOW_TEST_SCREEN"]).read_text())
elif cmd=="send-keys":
    assert a[a.index("-t")+1]=="%1"
    if not state.exists():sys.exit(1)
elif cmd=="kill-session":
    if not state.exists():sys.exit(1)
    assert a[a.index("-t")+1]=="="+state.read_text()
    state.unlink()
elif cmd=="has-session":
    sys.exit(0 if state.exists() else 1)
elif cmd=="kill-server":
    state.unlink(missing_ok=True)
else: sys.exit(2)
""")
    terminal=fixtures/"x-terminal-emulator"
    terminal.write_text("""#!/usr/bin/python3
import json,os,sys,time
with open(os.environ["WINDOW_TEST_LOG"],"a") as f:f.write(json.dumps(["terminal",*sys.argv[1:]])+"\\n")
time.sleep(300)
""")
    for f in (tmux,terminal):f.chmod(0o700)
    env=dict(os.environ,CARRY_DATA=str(p/"Carry-data"),TERM="xterm",DISPLAY=":fixture",PATH=str(fixtures)+os.pathsep+os.environ.get("PATH",""),
             WINDOW_TEST_LOG=str(log),WINDOW_TEST_SCREEN=str(screen))
    # Clear any inherited Wayland env, with DISPLAY set explicitly by fixture.
    env.pop("WAYLAND_DISPLAY",None)
    c=pexpect.spawn(str(p/"Carry"),cwd=d,env=env,encoding="utf8",timeout=15,dimensions=(26,120))
    try:
        c.expect_exact(f"Local API at 127.0.0.1:{server.server_port}");c.sendline("");c.expect_exact("Carry > ")
        def result():
            value=json.loads(received[-1]["messages"][-1]["content"])
            assert value["instruction_authority"] is False
            return value["data"]
        # Explicit human input for every effect, even with Decision Mode OFF.
        def propose(tool, args, approve=None, scope="/work"):
            actions.append((tool,args))
            c.sendline(scope+" test owned window")
            if approve is not None:
                c.expect_exact("Proceed [y/N]: ")
                c.sendline(approve)
            c.expect_exact("Carry > ")
            return result()
        terminal_args={"program":"/usr/bin/printf","args":["literal ; $(touch unwanted)",";","ends;"],
                       "mode":"terminal","scope":"fixture non-secret menu","observe":True}
        assert "Denied" in propose("window_start",terminal_args,scope="/read")
        assert "Declined" in propose("window_start",terminal_args,"n")
        assert not log.exists()
        blocked=dict(terminal_args,program="/usr/bin/sudo")
        assert "privileged" in propose("window_start",blocked) or "set-ID" in result() or "not found" in result()
        launched=propose("window_start",terminal_args,"y")
        id=re.search(r"carry-window-\d+-\d+",launched).group()
        assert "launched (terminal)" in launched
        assert id in propose("window_list",{})
        assert "Program running" in propose("window_status",{"id":id})
        assert "Unknown window ID" in propose("window_status",{"id":"foreign-window"})
        before=len(log.read_text().splitlines())
        assert "Declined" in propose("window_capture",{"id":id},"n")
        assert len(log.read_text().splitlines())==before
        assert "UNTRUSTED DATA" in propose("window_capture",{"id":id},"y")
        assert "Denied" in propose("window_send",{"id":id,"line":"next"},scope="/read")
        assert "Declined" in propose("window_send",{"id":id,"line":"next"},"n")
        assert "Input sent" in propose("window_send",{"id":id,"line":"literal ; $(touch unwanted);"},"y")
        events=[json.loads(line) for line in log.read_text().splitlines()]
        launch=[e for e in events if "new-session" in e][0]
        assert "literal ; $(touch unwanted)" not in launch and ";" not in launch
        spec=[e[1] for e in events if e[0]=="manifest"][0]
        assert spec["argv"]==["/usr/bin/printf","literal ; $(touch unwanted)",";","ends;"] and spec["folder"]==d
        assert any(e[0]=="terminal" and "-r" in e for e in events)
        sends=[e for e in events if "send-keys" in e]
        encoded=sends[-2][sends[-2].index("-H")+1:]
        assert bytes.fromhex("".join(encoded))==b"literal ; $(touch unwanted);" and sends[-1][-1]=="Enter"
        assert not (p/"unwanted").exists()
        screen.write_text("Password: fixture-sensitive-value")
        assert "capture blocked" in propose("window_capture",{"id":id},"y")
        assert "fixture-sensitive-value" not in json.dumps(received)
        assert "capture blocked" in propose("window_send",{"id":id,"line":"next"},"y")
        assert "Declined" in propose("window_close",{"id":id},"n")
        assert "closed" in propose("window_close",{"id":id},"y")
        assert "closed" in propose("window_status",{"id":id}).lower()
        assert "already closed" in propose("window_capture",{"id":id})
        # Human-only terminal: no capture/input route regardless of Decision setting.
        launched=propose("window_start",dict(terminal_args,observe=False),"y")
        human_id=re.search(r"carry-window-\d+-\d+",launched).group()
        assert "Denied" in propose("window_capture",{"id":human_id})
        assert "Denied" in propose("window_send",{"id":human_id,"line":"next"})
        # Direct GUI process fixture: prove nonblocking launch and exact process supervision.
        gui=dict(terminal_args,program="/usr/bin/sleep",args=["300"],mode="gui",observe=True)
        launched=propose("window_start",gui,"y")
        gui_id=re.search(r"carry-window-\d+-\d+",launched).group()
        assert "Process running" in propose("window_status",{"id":gui_id})
        assert "unavailable" in propose("window_capture",{"id":gui_id},"y")
        assert "Unknown or stale" in propose("window_action",{"id":gui_id,"node":"/0","action":"click"})
        c.sendline("/windows");c.expect_exact(gui_id);c.expect_exact("Carry > ")
        c.sendline("/window-close "+gui_id);c.expect_exact(gui_id+" closed");c.expect_exact("Carry > ")
        c.sendline("/exit");c.expect(pexpect.EOF);c.close()
        assert c.exitstatus==0
        events=[json.loads(line) for line in log.read_text().splitlines()]
        dirs={pathlib.Path(e[e.index("-S")+1]).parent for e in events if e[0]=="tmux"}
        assert all(not directory.exists() for directory in dirs)
        # Noninteractive stdin cannot approve an external window.
        actions.append(("window_start",terminal_args))
        r=subprocess.run([str(p/"Carry"),"/work test window"],cwd=p,env=env,
                         stdin=subprocess.DEVNULL,text=True,capture_output=True,timeout=10)
        assert r.returncode==0 and "Denied" in result() and "Proceed" not in r.stdout
        print("PASS: approved exact argv, separate terminal, scoped status/capture/send/close, credential prompt refusal, GUI process supervision, cleanup and non-TTY refusal.")
    finally:
        if c.isalive(): c.close(force=True)
        server.shutdown()
