# pyhttp — HTTP/1.1 Server from Scratch

A lightweight, multithreaded HTTP/1.1 server built from scratch in Python using **only the standard library**.

Built to understand how HTTP works under the hood: raw TCP sockets, request parsing, response construction, and concurrent connection handling.

## Features

- **Raw socket implementation** — no `http.server`, no frameworks
- **HTTP/1.1 persistent connections** with `Connection: close` support
- **Multithreaded** — handles concurrent clients via `threading`
- **Gzip compression** — responds with compressed body when client supports it
- **Static file serving** with automatic MIME type detection
- **File uploads** via POST to `/files/` endpoint
- **Path traversal protection** — prevents `../../` attacks on file endpoints
- **Structured logging** with Python's `logging` module
- **CLI interface** with `argparse` for host, port, and directory configuration
- **Graceful shutdown** on `Ctrl+C`

## Quick Start

```bash
# Clone and run
git clone https://github.com/priyansu-dash/pyhttp.git
cd pyhttp

# Start the server
python -m app.main

# Or with options
python -m app.main --host 0.0.0.0 --port 8080 --directory ./public
```

## Usage

```
usage: main.py [-h] [--host HOST] [--port PORT] [--directory DIRECTORY]

A lightweight HTTP/1.1 server built from scratch using Python sockets.

options:
  -h, --help            show this help message and exit
  --host HOST           Address to bind to (default: localhost)
  --port PORT, -p PORT  Port to listen on (default: 4221)
  --directory DIR, -d DIR
                        Directory to serve files from via /files/ endpoint
```

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Health check, returns `200 OK` |
| GET | `/echo/<text>` | Echoes back `<text>`, supports gzip |
| GET | `/user-agent` | Returns the client's User-Agent string |
| GET | `/files/<name>` | Serves a file from the configured directory |
| POST | `/files/<name>` | Uploads/creates a file in the configured directory |

## Examples

```bash
# Echo with gzip
curl -v --compressed http://localhost:4221/echo/hello

# Check user-agent
curl http://localhost:4221/user-agent

# Serve files from a directory
python -m app.main -d ./public
curl http://localhost:4221/files/index.html

# Upload a file
curl -X POST -d "file contents here" http://localhost:4221/files/test.txt
```

## Architecture

```
app/
└── main.py          # Single-module server (~180 lines)
    ├── parse_request()       — HTTP request parser
    ├── build_response()      — HTTP response builder
    ├── route_request()       — URL router
    ├── handle_echo()         — /echo endpoint
    ├── handle_files()        — /files endpoint with MIME detection
    ├── handle_connection()   — Per-client connection loop
    └── main()                — Server entrypoint with argparse CLI
```

The server uses a **thread-per-connection** model: the main thread accepts incoming TCP connections, and each connection is handed off to a daemon thread that handles the full HTTP request/response lifecycle, including keep-alive.

## What I Learned

- How HTTP/1.1 request/response framing works at the byte level
- TCP socket programming and the `accept → recv → send` lifecycle
- Thread-based concurrency for handling multiple clients
- Content negotiation (Accept-Encoding → gzip)
- Security considerations like path traversal prevention

## License

MIT
