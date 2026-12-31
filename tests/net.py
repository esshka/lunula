#!/usr/bin/env python3
"""std/net: fetch from a local web server, then from a port nobody listens on."""
import http.server, subprocess, sys, threading

class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b'x' * 10000)   # needs several recv calls
    def log_message(s, *a): pass

def fetch(port): return subprocess.run(['bin/lunula', 'run', 'tests/net.lun', '127.0.0.1', str(port)], capture_output=True, text=True).stdout

srv = http.server.HTTPServer(('127.0.0.1', 0), Page)
threading.Thread(target=srv.serve_forever, daemon=True).start()
up = fetch(srv.server_port)
srv.shutdown(); srv.server_close()
down = fetch(srv.server_port)
ok = up.startswith('HTTP/1.0 200 OK (10') and down.startswith('no connection')
if not ok: print('up:', up, 'down:', down)
sys.exit(not ok)
