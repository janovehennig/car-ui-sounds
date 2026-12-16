"""Local preview server: python3 tools/serve.py [port]  (default 8000)

Same as `python3 -m http.server`, but with a larger connection backlog. The plain
command can drop some of the page's parallel sound requests (ERR_CONNECTION_RESET),
which the page then reports as "Not found or unreadable". No dependencies.
"""
import functools, http.server, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 64


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
with Server(("127.0.0.1", port), handler) as httpd:
    print(f"Serving {ROOT} at http://localhost:{port}/  (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
