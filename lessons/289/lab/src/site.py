#!/usr/bin/env python3
"""The ticket seller's web program. Python's standard library only.

    site.py --name server --port 80
    site.py --name server --port 443 --tls site.crt site.key
    site.py --name app1 --bind 10.0.1.11 --port 8080

It has a real limit. It has --workers workers (default 4), and a request takes one of them
--work-ms of work (default 20). The requests wait in one line, first come, first served,
and a request that has waited --patience-ms (default 1000) in the line gets
"503 Service Unavailable" instead of the page.
"""
import argparse
import queue
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs


LOG = threading.Lock()


class Job:
    """One request in the line."""
    def __init__(self):
        self.lock, self.done = threading.Lock(), threading.Event()
        self.started = self.gone = False


def worker(site):
    """A worker takes the next request from the line and does its work."""
    while True:
        job = site.line.get()
        with job.lock:
            if job.gone:                            # its buyer already got a 503
                continue
            job.started = True
        time.sleep(site.work)
        job.done.set()


class Site(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        stamp = time.strftime("%d/%b/%Y %H:%M:%S")
        with LOG:
            print(f"{client_address[0]} - - [{stamp}] no request: {type(error).__name__}: {error}", flush=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def setup(self):
        if self.server.tls:                         # the TLS handshake, before any HTTP
            self.request = self.server.tls.wrap_socket(self.request, server_side=True)
        super().setup()

    def finish(self):
        super().finish()
        if self.server.tls:                         # say goodbye in TLS too, so the other side
            try:                                    # knows the answer is whole
                self.request.settimeout(1)
                self.request.unwrap()
            except (OSError, ssl.SSLError):
                pass

    def page(self, status, text):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def work(self):
        """One request's work. False when no worker came free in time."""
        job = Job()
        self.server.line.put(job)
        if not job.done.wait(self.server.patience):
            with job.lock:
                if not job.started:                 # still in the line: give up
                    job.gone = True
                    return False
            job.done.wait()                         # a worker has it: the page is on its way
        return True

    def who(self):
        lines = [f"Served by: {self.server.name}",
                 f"Your address, as this server sees it: {self.client_address[0]}"]
        if self.headers.get("X-Forwarded-For"):
            lines.append(f"The balancer says it forwards for: {self.headers['X-Forwarded-For']}")
        return "\n".join(lines) + "\n"

    def do_GET(self):
        if self.path == "/health":
            return self.page(200, "ok\n")
        if not self.work():
            return self.page(503, "Too many buyers right now. Try again.\n")
        self.page(200, "tickets.example.com\nThe sale opens Friday at 10:00 AM.\n" + self.who())

    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        if not self.work():
            return self.page(503, "Too many buyers right now. Try again.\n")
        self.page(200, f"Welcome back, {form.get('email', ['?'])[0]}.\n" + self.who())

    def log_message(self, fmt, *args):
        if getattr(self, "path", "") == "/health":  # the balancer's own checks stay out of the log
            return
        with LOG:                                   # one line at a time
            print(f"{self.client_address[0]} - - [{self.log_date_time_string()}] {fmt % args}", flush=True)


parser = argparse.ArgumentParser()
parser.add_argument("--name", default="server")
parser.add_argument("--bind", default="0.0.0.0")
parser.add_argument("--port", type=int, default=80)
parser.add_argument("--tls", nargs=2, metavar=("CERTIFICATE", "KEY"))
parser.add_argument("--workers", type=int, default=4)
parser.add_argument("--work-ms", type=float, default=20)
parser.add_argument("--patience-ms", type=float, default=1000)
args = parser.parse_args()

site = Site((args.bind, args.port), Handler)
site.name = args.name
site.line = queue.Queue()
site.work = args.work_ms / 1000
site.patience = args.patience_ms / 1000
site.tls = None
if args.tls:
    site.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    site.tls.minimum_version = ssl.TLSVersion.TLSv1_3
    site.tls.load_cert_chain(*args.tls)
print(f"{args.name}: listening on {args.bind} port {args.port}, {'TLS 1.3' if args.tls else 'no TLS'}, "
      f"{args.workers} workers, {args.work_ms:g} ms of work a request", flush=True)
for _ in range(args.workers):
    threading.Thread(target=worker, args=(site,), daemon=True).start()
site.serve_forever()
