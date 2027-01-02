#!/usr/bin/env python3
"""std/net: fetch from a web server of Python, and from a port nobody listens on; a server and a client in Lunula; the example."""
import os, pathlib
import http.client, http.server, socket, subprocess, sys, tempfile, threading

class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(b'x' * 10000)   # needs several recv calls
    def log_message(s, *a): pass

def fetch(port): return subprocess.run(['bin/lunula', 'run', 'tests/net.lun', '127.0.0.1', str(port)], capture_output=True, text=True, check=True).stdout

srv = http.server.HTTPServer(('127.0.0.1', 0), Page)
threading.Thread(target=srv.serve_forever, daemon=True).start()
up = fetch(srv.server_port)
srv.shutdown(); srv.server_close()
down = fetch(srv.server_port)
ok = up.startswith('HTTP/1.0 200 OK (10') and down.startswith('no connection')
if not ok: print('up:', up, 'down:', down)

def server(*args):
    """start a server in Lunula; returns it and its first line, the address"""
    p = subprocess.Popen(args, stdout=subprocess.PIPE, text=True)
    return p, p.stdout.readline().strip()

with tempfile.TemporaryDirectory(dir='tmp' if os.name == 'nt' else '/tmp') as d:        # a socket path is short, and TMPDIR on macOS is not
    if os.name == 'nt': d = pathlib.Path(d).relative_to(pathlib.Path.cwd()).as_posix() if os.path.isabs(d) else pathlib.Path(d).as_posix()
    exe = f'{d}/p.exe'
    build = lambda src: subprocess.run(['bin/lunula', 'build', src, '-o', exe], check=True)
    build('tests/sockets.lun')
    for where in [], [f'{d}/s']:                           # TCP, then a Unix socket
        p, to = server(exe, 'serve', *where)
        try:
            talk = subprocess.run([exe, 'talk', to], capture_output=True, text=True, timeout=60, check=True).stdout.split('\n')
            served = p.communicate(timeout=60)[0]
        finally: p.kill()
        if len(talk) != 4 or talk[0] != 'you said hello' or len(talk[1]) != 9009 or talk[2] != 'you said stop' or served != '4 clients\n' or p.returncode:
            ok = False; print('server and client', where, talk, served, p.returncode)
    open(f'{d}/in.lun', 'w').write('(defn main [] (net/close 0) (match (.line (fs/stdin)) ((Ok l) (println (.or-else l "end"))) ((Err e) (println e))))')
    open(f'{d}/in.txt', 'w').write('the input\n'); build(f'{d}/in.lun')
    with open(f'{d}/in.txt') as file: got = [subprocess.run([exe], capture_output=True, text=True, **i).stdout for i in ({'stdin': file}, {'input': 'the input\n'})]
    if got != ['the input\n'] * 2: ok = False; print('net/close 0 closed the input, a file or a pipe:', got)
    build('examples/server.lun')
    p, url = server(exe)
    try:
        host = url.removeprefix('http://')
        def get(path):
            c = http.client.HTTPConnection(host, timeout=60); c.request('GET', path); r = c.getresponse(); return r.status, r.read()
        socket.create_connection(('127.0.0.1', int(host.split(':')[1]))).close()   # a client that asks nothing
        got = get('/'), get('/nope'), get('/')
    finally: p.kill(); p.wait()
    if [s for s, _ in got] != [200, 404, 200] or not got[2][1].endswith(b'number 2</p>'): ok = False; print('examples/server.lun:', url, got)
sys.exit(not ok)
