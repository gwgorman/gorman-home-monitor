"""Loopback-only preview with live read-only discovery; no telemetry collectors."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from types import SimpleNamespace
import server
server.HOSTS={'127.0.0.1:8782','127.0.0.1:18782'}
c=server.SonosController();c.start()
httpd=server.ThreadingHTTPServer(('127.0.0.1',8782),server.Handler)
httpd.monitor=SimpleNamespace(music=c,snapshot=lambda:server.read('http://127.0.0.1:8780/api/status'))
try:httpd.serve_forever()
finally:c.stop();httpd.server_close()
