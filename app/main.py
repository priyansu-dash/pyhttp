import socket
import threading
import argparse
import os
import sys
import gzip
import mimetypes
import logging
from datetime import datetime, timezone

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("httpserver")


def parse_request(data: str) -> tuple[str, str, dict, str]:
    """Parse raw HTTP request bytes into method, path, headers dict and body string."""
    parts = data.split("\r\n\r\n", 1)
    headers_part = parts[0]
    body = parts[1] if len(parts) > 1 else ""

    lines = headers_part.splitlines()
    request_line = lines[0]
    method, path, _ = request_line.split(" ", 2)

    headers = {}
    for line in lines[1:]:
        if ":" in line:
            key, value = line.split(":", 1)
            headers[key.strip().lower()] = value.strip()

    return method, path, headers, body


def build_response(
    status_code: int,
    status_text: str,
    body: bytes = b"",
    content_type: str = "text/plain",
    extra_headers: dict | None = None,
    close: bool = False,
) -> bytes:
    """Build a complete HTTP/1.1 response from components."""
    headers = {
        "Content-Type": content_type,
        "Content-Length": str(len(body)),
        "Server": "pyhttp/1.0",
        "Date": datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT"),
    }
    if close:
        headers["Connection"] = "close"
    if extra_headers:
        headers.update(extra_headers)

    header_lines = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
    response_line = f"HTTP/1.1 {status_code} {status_text}\r\n"
    return (response_line + header_lines + "\r\n").encode("utf-8") + body


def handle_connection(conn: socket.socket, directory: str | None) -> None:
    """Handle a single client connection, supporting HTTP/1.1 keep-alive."""
    addr = conn.getpeername()
    logger.info("Connection opened from %s:%d", addr[0], addr[1])

    with conn:
        while True:
            try:
                data = conn.recv(4096).decode("utf-8")
                if not data:
                    break

                method, path, headers, body = parse_request(data)
                logger.info('%s:%d  %s %s', addr[0], addr[1], method, path)

                # Read remaining body if Content-Length exceeds what we received
                content_length = int(headers.get("content-length", 0))
                while len(body) < content_length:
                    more = conn.recv(4096).decode("utf-8")
                    if not more:
                        break
                    body += more

                close_connection = headers.get("connection", "").lower() == "close"

                # --- Routing ---
                response = route_request(method, path, headers, body, directory, close_connection)
                conn.sendall(response)

                if close_connection:
                    break

            except Exception:
                logger.exception("Error handling request from %s:%d", addr[0], addr[1])
                break

    logger.info("Connection closed from %s:%d", addr[0], addr[1])


def route_request(
    method: str,
    path: str,
    headers: dict,
    body: str,
    directory: str | None,
    close: bool,
) -> bytes:
    """Route an HTTP request to the appropriate handler and return the response bytes."""

    if path == "/":
        return build_response(200, "OK", b"OK", close=close)

    if path.startswith("/echo/"):
        return handle_echo(path[6:], headers, close)

    if path == "/user-agent":
        ua = headers.get("user-agent", "")
        return build_response(200, "OK", ua.encode("utf-8"), close=close)

    if path.startswith("/files/") and directory:
        return handle_files(method, path[7:], body, directory, headers, close)

    return build_response(404, "Not Found", b"Not Found", close=close)


def handle_echo(text: str, headers: dict, close: bool) -> bytes:
    """Handle /echo/<text> — returns the text, optionally gzip-compressed."""
    accept_encoding = headers.get("accept-encoding", "")
    encodings = [e.strip() for e in accept_encoding.split(",")]

    if "gzip" in encodings:
        compressed = gzip.compress(text.encode("utf-8"))
        return build_response(
            200, "OK", compressed,
            extra_headers={"Content-Encoding": "gzip"},
            close=close,
        )

    return build_response(200, "OK", text.encode("utf-8"), close=close)


def handle_files(
    method: str,
    filename: str,
    body: str,
    directory: str,
    headers: dict,
    close: bool,
) -> bytes:
    """Handle /files/<filename> — serve or upload files with proper MIME types."""
    filepath = os.path.realpath(os.path.join(directory, filename))

    # Prevent path traversal attacks (e.g. /files/../../etc/passwd)
    if not filepath.startswith(os.path.realpath(directory)):
        logger.warning("Path traversal attempt blocked: %s", filename)
        return build_response(403, "Forbidden", b"Forbidden", close=close)

    if method == "GET":
        if os.path.isfile(filepath):
            mime_type, _ = mimetypes.guess_type(filepath)
            if mime_type is None:
                mime_type = "application/octet-stream"

            with open(filepath, "rb") as f:
                content = f.read()

            return build_response(200, "OK", content, content_type=mime_type, close=close)

        return build_response(404, "Not Found", b"Not Found", close=close)

    if method == "POST":
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w") as f:
            f.write(body)
        return build_response(201, "Created", b"Created", close=close)

    return build_response(405, "Method Not Allowed", b"Method Not Allowed", close=close)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="A lightweight HTTP/1.1 server built from scratch using Python sockets."
    )
    parser.add_argument(
        "--host", default="localhost", help="Address to bind to (default: localhost)"
    )
    parser.add_argument(
        "--port", "-p", type=int, default=4221, help="Port to listen on (default: 4221)"
    )
    parser.add_argument(
        "--directory", "-d", type=str, default=None,
        help="Directory to serve files from via /files/ endpoint",
    )
    args = parser.parse_args()

    server_socket = socket.create_server((args.host, args.port), reuse_port=False)
    logger.info("Server listening on http://%s:%d", args.host, args.port)
    if args.directory:
        logger.info("Serving files from: %s", os.path.abspath(args.directory))

    try:
        while True:
            conn, _ = server_socket.accept()
            thread = threading.Thread(target=handle_connection, args=(conn, args.directory), daemon=True)
            thread.start()
    except KeyboardInterrupt:
        logger.info("Shutting down server...")
        server_socket.close()
        sys.exit(0)


if __name__ == "__main__":
    main()
