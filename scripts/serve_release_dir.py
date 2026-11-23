"""Serve a local release directory for installer end-to-end tests (T22).

Usage: python scripts/serve_release_dir.py <directory> [--port 0]

Prints the bound port on the first stdout line and then serves forever.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--host", default="127.0.0.1")
    arguments = parser.parse_args()

    directory = arguments.directory.resolve()
    if not directory.is_dir():
        parser.error(f"not a directory: {directory}")

    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(directory)
    )
    with socketserver.ThreadingTCPServer((arguments.host, arguments.port), handler) as server:
        server.daemon_threads = True
        print(server.server_address[1], flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
