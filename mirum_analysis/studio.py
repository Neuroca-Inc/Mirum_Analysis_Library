"""Mirum's single-user dashboard. HTTP is limited to this machine and this session."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import sys
import threading
from urllib.parse import quote,unquote,urlsplit
import webbrowser

from . import instruments, recordings, upstream
from .report import template, UI
from .studio_jobs import Workspace, PACKAGE

ASSETS = {'style.css','studio.css','analysis.css','experiments.css',
          'source-tools.js','board.js','plots.js','data.js','plotly.min.js','studio.js','analysis.js','experiments.js'}


def homepage():
    catalog=json.dumps(instruments.catalog(),ensure_ascii=True,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    return (UI/'studio.html').read_text(encoding='utf8').replace('<!--TOOLS-->',catalog)


def source_browser():
    rows = []
    for tool in upstream.catalog()['files']:
        if tool['kind'] == 'code':
            options, _ = upstream.verified_tool(tool)
            rows.append({key: options[key] for key in ('file', 'repo', 'flags', 'path_bindings', 'syntax_error')
                         if options.get(key)})
    payload = json.dumps(rows, separators=(',', ':')).replace('<', r'\u003c')
    page = (UI / 'source-tools.html').read_text(encoding='utf8')
    start, body = page.split('<script id="catalog" type="application/json">', 1)
    _, end = body.split('</script>', 1)
    return start + '<script id="catalog" type="application/json">' + payload + '</script>' + end


def _codec(obj):
    return json.dumps(obj,allow_nan=False,ensure_ascii=False,separators=(',',':')).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass  # Keep the session URL and local paths out of access logs.

    def _check(self):
        if self.headers.get('Host')!=self.server.address or not self.path.startswith(self.server.prefix):
            return False
        return self.headers.get('Sec-Fetch-Site','none') in ('same-origin','none')

    def _headers(self,kind,length,status=200,download=None,preview=False):
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(length))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','no-store')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        if preview:
            self.send_header('Content-Security-Policy',"sandbox allow-scripts allow-downloads allow-modals; frame-ancestors 'self'; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; worker-src blob:; connect-src 'none'; base-uri 'none'; form-action 'none'")
        else:
            self.send_header("X-Frame-Options","SAMEORIGIN")
        if download:
            self.send_header("Content-Disposition","attachment; filename*=UTF-8''"+quote(download,safe=''))
        self.end_headers()

    def _reply(self,result,status=200,kind="application/json; charset=utf-8"):
        b=result if isinstance(result,bytes) else _codec(result)
        self._headers(kind,len(b),status)
        self.wfile.write(b)

    def _file(self,p,kind,download=False,preview=False):
        with p.open('rb') as f:
            self._headers(kind,os.fstat(f.fileno()).st_size,download=p.name if download else None,preview=preview)
            shutil.copyfileobj(f,self.wfile)

    def do_GET(self):
        if not self._check():
            return self._reply({'error':'Invalid dashboard session'},403)
        route=unquote(urlsplit(self.path).path[len(self.server.prefix):])
        try:
            if route in ('','index.html','START.html'):
                return self._reply(self.server.home,kind='text/html; charset=utf-8')
            if route=='source-tools.html':
                return self._reply(source_browser().encode(), kind='text/html; charset=utf-8')
            if route=='charts.html':
                return self._reply(self.server.charts,kind='text/html; charset=utf-8')
            if route.startswith('mirum_analysis/ui/'):
                name=route[len('mirum_analysis/ui/'):]
                if name in ASSETS:
                    return self._file(UI/name,'text/css' if name.endswith('.css') else 'text/javascript')
            if route.startswith(('download/','preview/')):
                mode, jid, name=route.split('/',2)
                path=self.server.ws.artifact(jid,name)
                if mode=='download':
                    return self._file(path,'application/octet-stream',download=True)
                if path.name=='report.html':
                    return self._file(path,'text/html; charset=utf-8',preview=True)
        except (BrokenPipeError,ConnectionResetError):
            return
        except (KeyError,ValueError,OSError):
            pass
        self._reply({'error':'Unknown path'},404)

    def do_POST(self):
        origin='http://'+self.server.address
        if (not self._check() or self.headers.get('Origin')!=origin or
            self.headers.get('X-Mirum-Client')!='studio' or
            self.headers.get_content_type()!='application/json'):
            return self._reply({'error':'Invalid dashboard request'},403)
        w=self.server.ws
        action=self.path[len(self.server.prefix):]
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0 < length <= 10*1024*1024:
                raise ValueError("Request exceeds 10 MiB or is empty")
            a=json.loads(self.rfile.read(length))
            if not isinstance(a,dict):
                raise ValueError('Expected an object')
            if action=='status':
                result=w.status()
            elif action=='browse':
                result=w.browse(a.get('path',''))
            elif action=='recordings':
                result=recordings.discover(w.roots)
            elif action=='germ':
                result=recordings.inspect_run(w.resolve(a['path']))
            elif action=='run':
                result=w.run(a)
            elif action=='analyze':
                result=w.analysis(a)
            elif action=='source-tool':
                result=w.source_tool(a)
            elif action=='experiment':
                result=w.experiment(a)
            elif action=='job':
                result=w.detail(a['id'])
            elif action=='sample':
                result=w.sample(a['id'],a.get('cursor',0))
            elif action=='control':
                result=w.control(a)
            else:
                return self._reply({'error':'Unknown action'},404)
            self._reply(result)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._reply({'error':str(e) or type(e).__name__},400)


def serve(ws,port=0):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.ws=ws
    server.address=f'127.0.0.1:{server.server_port}'
    server.prefix='/'+secrets.token_urlsafe(24)+'/'
    server.url='http://'+server.address+server.prefix
    server.home=homepage().encode()
    server.charts=template(linked=True).encode()
    return server


def main(argv=None):
    p=argparse.ArgumentParser(description="Local Mirum dashboard for Linux")
    p.add_argument('--runtime',type=Path,default=os.environ.get("MIRUM_RUNTIME"),
                   help='Trusted Mirum root containing vdm_rt. Defaults to verified rc.2 beside this package.')
    p.add_argument('--workspace',type=Path,default=os.environ.get('MIRUM_WORKSPACE'),
                   help='Separate output folder on the work volume')
    p.add_argument('--input',type=Path,action='append',default=[],help='Additional read-only recording folder, repeatable')
    p.add_argument('--port',type=int,default=0,help='Loopback port, chosen automatically by default')
    p.add_argument('--no-browser',action='store_true',help='Print the local URL without opening a browser')
    p.add_argument('--allow-unisolated-source-tools',action='store_true',help='Explicitly allow trusted historical commands without Linux isolation')
    a=p.parse_args(argv)
    if sys.platform!='linux':
        p.error('The live controller requires Linux. The offline viewer is browser-only.')
    src=PACKAGE.parent
    default=src.parent/'Mirum_Workspace' if (src/'pyproject.toml').is_file() else Path.cwd()/'Mirum_Workspace'
    try:
        ws=Workspace(a.workspace or default,a.runtime,a.input,allow_unisolated_source_tools=a.allow_unisolated_source_tools)
    except (ValueError, OSError) as e:
        p.error(str(e))
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:
        with serve(ws,a.port) as server:
            print(f'Mirum  {server.url}\nWorkspace  {ws.root}\nRuntime  {ws.runtime or "Analysis only. Add --runtime to launch models."}\nPress Ctrl+C to close.',flush=True)
            if not a.no_browser:
                threading.Timer(0.3,webbrowser.open,args=(server.url,)).start()
            try:
                server.serve_forever(poll_interval=.25)
            except KeyboardInterrupt:
                print('Closing local session and stopping active work.',flush=True)
    finally:
        ws.close()
    return 0


if __name__=='__main__':
    raise SystemExit(main())

