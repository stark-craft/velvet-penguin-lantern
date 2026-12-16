"""Temporary, read-only TechAXis announcement; no application or data access."""
import argparse
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = b'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>Samsung TechAXis | A new home on Sampark</title>
<style>
:root{color-scheme:light;--ink:#111827;--muted:#566174;--blue:#1246cf;--line:#dce2ec}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;min-height:100svh;display:flex;flex-direction:column;background:#f8f9fb;color:var(--ink);font-family:"Segoe UI",Arial,Helvetica,sans-serif;-webkit-font-smoothing:antialiased}
.shell{width:min(1200px,100% - 96px);margin:0 auto}
header{min-height:86px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);gap:18px}
.brand{display:flex;align-items:center;gap:14px;font-size:20px;font-weight:750;letter-spacing:-.8px;white-space:nowrap}
.brand-mark{display:block;width:32px;height:32px;border:2px solid var(--blue);border-radius:50%;position:relative;transform:rotate(-35deg)}
.brand-mark:before{content:"";position:absolute;inset:4px 11px;border-left:2px solid var(--blue);border-right:2px solid var(--blue);border-radius:50%}
.brand-mark:after{content:"";position:absolute;left:2px;right:2px;top:13px;border-top:2px solid var(--blue)}
.header-note{font-size:12px;font-weight:650;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);text-align:right}
main{flex:1;display:flex;align-items:center;padding:64px 0 56px}
.hero{display:grid;grid-template-columns:minmax(0,1.12fr) minmax(0,.88fr);gap:clamp(28px,5vw,80px);align-items:center}
.eyebrow{display:flex;align-items:center;gap:10px;font-size:12px;letter-spacing:.15em;font-weight:700;color:var(--blue);text-transform:uppercase}
.eyebrow:before{content:"";width:22px;height:2px;background:var(--blue)}
h1{font-weight:750;font-size:clamp(44px,5.8vw,82px);line-height:1.02;letter-spacing:-.061em;margin:24px 0}
h1 em{font-style:normal;color:var(--blue)}
.description{font-size:clamp(17px,1.6vw,20px);line-height:1.7;color:var(--muted);max-width:490px;margin:0}
.date{display:flex;align-items:center;gap:20px;margin:36px 0 0;padding:24px 0;border-top:1px solid var(--line);max-width:490px}
.date-day{font-size:64px;line-height:.9;letter-spacing:-.08em;font-weight:740;color:var(--ink)}
.date-detail{display:grid;gap:6px}
.date-detail span{font-size:11px;letter-spacing:.13em;text-transform:uppercase;font-weight:700;color:var(--blue)}
.date-detail time{font-size:21px;font-weight:650;letter-spacing:-.035em}
.visual{position:relative;min-height:440px;aspect-ratio:1/1.04;overflow:hidden;border-radius:28px;background:#102859;color:#fff;isolation:isolate;display:flex;flex-direction:column;justify-content:space-between;padding:30px 34px}
.visual:before{content:"";position:absolute;inset:0;z-index:-2;background:radial-gradient(ellipse at 75% 65%,#2461f1 0%,#163b91 37%,#102859 74%)}
.visual:after{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(90deg,transparent 49px,#ffffff0c 50px),linear-gradient(transparent 49px,#ffffff0c 50px);background-size:50px 50px;mask-image:linear-gradient(135deg,transparent,#000)}
.visual-label{display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:10px;font-weight:650;letter-spacing:.17em;text-transform:uppercase;color:#c2d4ff}
.visual-label span:last-child{border:1px solid #ffffff40;border-radius:30px;padding:7px 12px;letter-spacing:.1em}
.orbital{position:relative;flex:1;min-height:220px;display:grid;place-items:center}
.orbital svg{width:112%;height:auto;max-height:360px;overflow:visible}
.visual-bottom{border-top:1px solid #ffffff30;padding-top:22px;display:flex;justify-content:space-between;align-items:end;gap:12px}
.visual-bottom strong{display:block;font-size:clamp(24px,3vw,38px);line-height:1.08;letter-spacing:-.05em;font-weight:650}
.visual-bottom small{display:block;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#c2d4ff;margin-bottom:8px}
.arrow{font-size:34px;font-weight:300;color:#c2d4ff;line-height:1}
footer{border-top:1px solid var(--line);padding:22px 0 26px;display:flex;justify-content:space-between;align-items:center;gap:16px;font-size:12px;line-height:1.5;color:var(--muted)}
footer strong{color:var(--ink);font-weight:650}
@media(max-width:850px){.shell{width:calc(100% - 48px)}main{padding:44px 0}.hero{grid-template-columns:1fr;gap:20px}.visual{min-height:0;max-width:560px;width:100%;aspect-ratio:1.2/1}.description{max-width:580px}.date{margin-top:28px}h1{font-size:clamp(44px,9vw,72px)}}
@media(max-width:480px){.shell{width:calc(100% - 36px)}header{min-height:68px}.brand{font-size:17px;gap:9px}.brand-mark{width:30px;height:30px}.header-note{font-size:10px;letter-spacing:.06em}main{padding:36px 0}.visual{padding:22px;min-height:300px;border-radius:20px}.orbital{min-height:145px}.date-day{font-size:54px}.date-detail time{font-size:18px}footer{align-items:start;flex-direction:column;gap:5px}}
</style>
</head>
<body>
<header class="shell"><div class="brand"><span class="brand-mark" aria-hidden="true"></span>Samsung TechAXis</div><div class="header-note">Platform announcement</div></header>
<main class="shell">
<section class="hero" aria-labelledby="headline">
<div>
<div class="eyebrow">The next chapter</div>
<h1 id="headline">Your intelligence.<br>A new home.<br><em>On Sampark.</em></h1>
<p class="description">Samsung TechAXis is moving to Sampark. Your daily intelligence experience will soon be available in the place you already work.</p>
<div class="date"><div class="date-day" aria-hidden="true">18</div><div class="date-detail"><span>Planned launch</span><time datetime="2026-12-18">18 December 2026</time></div></div>
</div>
<div class="visual" aria-hidden="true">
<div class="visual-label"><span>Samsung TechAXis</span><span>Coming soon</span></div>
<div class="orbital">
<svg viewBox="0 0 420 300" fill="none" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="orb" x1="110" y1="50" x2="310" y2="270" gradientUnits="userSpaceOnUse"><stop stop-color="#dce8ff"/><stop offset="1" stop-color="#6795ff" stop-opacity=".15"/></linearGradient><radialGradient id="core"><stop stop-color="#c8dcff" stop-opacity=".65"/><stop offset="1" stop-color="#8ab2ff" stop-opacity="0"/></radialGradient></defs>
<circle cx="210" cy="150" r="118" fill="url(#core)"/>
<circle cx="210" cy="150" r="90" stroke="#b9d1ff" stroke-opacity=".55"/>
<circle cx="210" cy="150" r="70" stroke="#b9d1ff" stroke-opacity=".28"/>
<ellipse cx="210" cy="150" rx="91" ry="38" transform="rotate(-38 210 150)" stroke="url(#orb)" stroke-width="1.5"/>
<ellipse cx="210" cy="150" rx="91" ry="38" transform="rotate(38 210 150)" stroke="url(#orb)" stroke-width="1.5"/>
<ellipse cx="210" cy="150" rx="34" ry="90" stroke="#c9ddff" stroke-opacity=".48"/>
<path d="M210 60v180M120 150h180" stroke="#c9ddff" stroke-opacity=".27"/>
<ellipse cx="210" cy="150" rx="158" ry="55" transform="rotate(-25 210 150)" stroke="#b0c9ff" stroke-opacity=".55" stroke-width="1.4"/>
<ellipse cx="210" cy="150" rx="164" ry="64" transform="rotate(25 210 150)" stroke="#b0c9ff" stroke-opacity=".28"/>
<circle cx="210" cy="150" r="15" fill="#eaf2ff" fill-opacity=".94"/><circle cx="210" cy="150" r="25" stroke="#d4e4ff" stroke-opacity=".7"/>
<circle cx="335" cy="78" r="5" fill="#fff"/><circle cx="335" cy="78" r="11" stroke="#fff" stroke-opacity=".35"/>
<circle cx="88" cy="226" r="4" fill="#b5d2ff"/><circle cx="322" cy="208" r="3" fill="#b5d2ff"/>
<path d="M45 150h25m280 0h25M210 15v22m0 226v22" stroke="#b0c9ff" stroke-opacity=".45"/>
</svg>
</div>
<div class="visual-bottom"><div><small>Destination</small><strong>Sampark</strong></div><span class="arrow">&#8599;</span></div>
</div>
</section>
</main>
<footer class="shell"><span><strong>Samsung TechAXis</strong> &middot; Your Daily Intelligence</span><span>Thank you for being part of our journey.</span></footer>
</body>
</html>'''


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
