#!/usr/bin/env python3
"""Servidor local simples: http://localhost:8000 (precisa de HTTP por causa do alphaTab)."""
import functools
import http.server
import sys
from pathlib import Path

ROOT = Path(__file__).parent
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
print(f"Abrindo em http://localhost:{port}/web/")
http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
