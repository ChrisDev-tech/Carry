"""Vision is off by default; only explicit, supported local image requests send pixels."""
import base64
import http.server
import json
import os
from pathlib import Path
import pexpect
import shutil
import struct
import subprocess
import tempfile
import threading
import zlib

root=Path(__file__).resolve().parents[1]
requests=[]
vision=True
def png(width=1,height=1):
    """Make a bounded deterministic PNG test image."""
    def chunk(name,data):return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"\0\xff\0\0"))+chunk(b"IEND",b"")
class Mock(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200);self.end_headers()
        self.wfile.write(json.dumps({"modalities":{"vision":vision}} if self.path=="/props" else {"data":[{"id":"local-vision"}]}).encode())
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(body)
        self.send_response(200);self.end_headers()
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"VISION_OK"}}]}\n\ndata: [DONE]\n\n')
with tempfile.TemporaryDirectory() as d:
    p=Path(d);exe=p/"Carry";shutil.copy(root/"Carry",exe)
    data=p/"data";data.mkdir();prefs=data/"carry.settings"
    image=p/"photo with spaces.png";image.write_bytes(png())
    env=dict(os.environ,HOME=d,CARRY_DATA=str(data),TERM="xterm")
    with http.server.HTTPServer(("127.0.0.1",0),Mock) as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        def execute(q):
            return subprocess.run([exe,q],cwd=p,env=env,stdin=subprocess.DEVNULL,text=True,capture_output=True,timeout=12)
        try:
            prefs.write_text(f'"" {server.server_port}\n')
            q=f'/image "{image}" What color?'
            denied=execute(q);assert denied.returncode!=0 and "Vision is OFF" in denied.stderr and not requests
            # Actual TUI persists ON with Local API selected; no projector needed for an external API.
            c=pexpect.spawn(str(exe),["--config"],cwd=d,env=env,encoding="utf8",timeout=12,dimensions=(26,120))
            try:
                c.expect_exact("H Settings [Show]");c.send("h");c.expect_exact("Vision")
                c.send("v\n");c.expect_exact("Carry > ")
                assert "vision=on" in prefs.read_text()
                c.sendline("/exit");c.expect(pexpect.EOF)
            finally:c.close(force=True)
            result=execute(q)
            assert result.returncode==0 and "VISION_OK" in result.stdout,(result.stdout,result.stderr)
            assert len(requests)==1
            body=requests[0]
            assert "tools" not in body and len(body["messages"])==2 and body["messages"][-1]["role"]=="user"
            parts=body["messages"][-1]["content"]
            assert parts[0]["text"]=="What color?"
            assert parts[1]["image_url"]["url"]=="data:image/png;base64,"+base64.b64encode(image.read_bytes()).decode()
            assert "data:image/" not in prefs.read_text()
            vision=False
            denied=execute(q);assert denied.returncode!=0 and "No image was sent" in denied.stderr and len(requests)==1
            vision=True
            image.write_bytes(png(10000,10000));denied=execute(q);assert denied.returncode!=0 and "megapixels" in denied.stderr and len(requests)==1
            image.write_bytes(b"not an image");denied=execute(q);assert denied.returncode!=0 and "PNG and JPEG" in denied.stderr and len(requests)==1
            assert execute("/vision off").returncode==0 and "vision=off" in prefs.read_text()
        finally:server.shutdown();worker.join()
print("PASS: terminal-only image, TUI default OFF/on/off, capability gate, bounded image, no tools or persisted pixels.")
