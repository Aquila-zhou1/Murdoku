"""Local Murdoku editor: python app.py, then http://127.0.0.1:8765."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from language import Model, PuzzleError, FIXED_RULES, FURNITURE
from solver import solve
from llm import translate, public_config

ROOT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, body, content_type='application/json; charset=utf-8'):
        raw = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try: self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError): pass

    def do_GET(self):
        paths = {'/': ('index.html', 'text/html'), '/index.html': ('index.html', 'text/html'),
                 '/example': ('example.json', 'application/json'), '/language': ('CLUE_LANGUAGE.md', 'text/plain')}
        if self.path == '/config':
            self.respond(200, json.dumps(dict(public_config(), furniture=FURNITURE, fixed_rules=FIXED_RULES)))
        elif self.path in paths:
            file, kind = paths[self.path]
            self.respond(200, (ROOT / file).read_text(encoding='utf-8'), kind + '; charset=utf-8')
        else:
            self.respond(404, json.dumps({'error': 'Not found.'}))

    def do_POST(self):
        if self.path not in ('/solve', '/validate', '/validate-map', '/translate'):
            self.respond(404, json.dumps({'error': 'Not found.'})); return
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + self.headers.get('Host', ''):
            self.respond(403, json.dumps({'error': 'Cross-origin requests are not allowed.'})); return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 250000: raise PuzzleError('Request must be between 1 and 250,000 bytes.')
            data = json.loads(self.rfile.read(size))
            if self.path == '/translate': result = translate(data)
            elif self.path == '/solve': result = solve(data)
            else:
                m = Model(data, parse_clues=self.path == '/validate')
                result = {'message': 'Map, metadata, and formal clue syntax are valid. Solve to check consistency.', 'clue_count': len(m.lines)}
            self.respond(200, json.dumps(result))
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            self.respond(400, json.dumps({'error': str(exc)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Local Murdoku editor and solver')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Murdoku is running at http://127.0.0.1:{args.port}', flush=True)
    print('Press Ctrl+C to stop.', flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
