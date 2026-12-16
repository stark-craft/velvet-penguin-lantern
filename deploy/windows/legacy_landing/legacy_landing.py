"""Temporary, read-only TechAXis announcement; no application or data access."""
import argparse
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = b'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Samsung TechAXis | Moving to Sampark</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;min-height:100svh;display:flex;flex-direction:column;background:radial-gradient(ellipse at 50% 15%,#244674,#101d38 60%);color:#fff;font-family:Arial,Helvetica,sans-serif}header,footer{width:min(1100px,100%);margin:auto;padding:26px 32px;color:#b9c8df}header{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #34425d;font-size:14px;letter-spacing:3px}header strong{font-size:20px;letter-spacing:2px;color:#fff}main{flex:1;display:grid;place-items:center;text-align:center;padding:48px 24px}.content{max-width:900px}.eyebrow{color:#a9c5ff;font-size:13px;letter-spacing:3px;font-weight:bold}h1{font-size:clamp(36px,6vw,72px);line-height:1.08;letter-spacing:-.035em;margin:20px 0}p{font-size:clamp(17px,2vw,22px);line-height:1.5;color:#b9c8df}.launch{display:inline-block;border:1px solid #48618a;border-radius:18px;background:#ffffff09;padding:24px 40px;margin:24px auto 8px}.launch span{display:block;color:#a9c5ff;letter-spacing:2px;font-size:12px;font-weight:bold;margin-bottom:10px}.launch strong{font-size:clamp(23px,4vw,36px)}footer{text-align:center;font-size:13px;border-top:1px solid #34425d}@media(max-width:480px){header,footer{padding:20px}header{letter-spacing:1px}.launch{padding:22px}}
</style></head><body><header><strong>SAMSUNG</strong><span>TECHAXIS</span></header>
<main><div class="content"><div class="eyebrow">A NEW CHAPTER BEGINS</div>
<h1>Samsung TechAXis is moving to Sampark.</h1>
<p>Your daily intelligence experience is getting a new home.</p>
<div class="launch"><span>PLANNED LAUNCH</span><strong>18 December 2026</strong></div>
<p>Find us on Sampark soon.</p></div></main>
<footer>Samsung TechAXis &middot; Your Daily Intelligence</footer></body></html>'''


class AnnouncementHandler(BaseHTTPRequestHandler):
    server_version = "TechAXis-Landing"
    sys_version = ""

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, format, *args):
        pass  # No employee identifiers or request paths in logs.

    def send_notice(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGE)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(PAGE)
        self.close_connection = True

    def do_GET(self):
        self.send_notice(True)

    def do_HEAD(self):
        self.send_notice(False)


class AnnouncementServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="107.109.202.178")
    parser.add_argument("--port", type=int, default=80)
    args = parser.parse_args()
    with AnnouncementServer((args.bind, args.port), AnnouncementHandler) as server:
        print(f"[LANDING] Announcement online at http://{args.bind}:{args.port}/", flush=True)
        print("[LANDING] No backend, scheduler, or employee database loaded.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("[LANDING] Stopped.", flush=True)


if __name__ == "__main__":
    main()
