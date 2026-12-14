#!/usr/bin/env bash
# TechAXis temporary bootstrap administrator test. Run as the authorized backend owner.
set -Eeuo pipefail
umask 077
ROOT=/data/AUTO/s.vineet/techaxis
PROD="$ROOT/releases/production"
BACKEND="$PROD/backend"
ENVFILE="$BACKEND/.env"
PY="$ROOT/venv/bin/python"
HOST=107.108.92.189
PORT=18080
STATE="$PROD/backups/admin_test"
BACKUP="$STATE/env.before-test"
EXPECTED="$STATE/env.test"
LOGDIR="$PROD/logs"
MODE=${1:-status}
case "$MODE" in status|enable|rollback|restart) ;; *) echo 'Usage: bash techaxis-admin-test.sh {status|enable|rollback|restart}'; exit 2;; esac
[[ -x "$PY" && -f "$ENVFILE" && -d "$BACKEND" ]] || { echo 'Production paths not found; stop.'; exit 1; }
[[ -O "$ENVFILE" ]] || { echo 'Run as the authorized Linux backend owner; do not use sudo blindly.'; exit 1; }
mkdir -p "$STATE" "$LOGDIR"
chmod 700 "$STATE"
exec 9>"$STATE/operation.lock"
flock -n 9 || { echo 'Another admin-test operation is running.'; exit 1; }

# Inspect only the few nonsecret settings relevant to this procedure.
check_env() {
  "$PY" - "$ENVFILE" <<'PY'
import os, sys
from dotenv import dotenv_values
v = dotenv_values(sys.argv[1], interpolate=False)
required = {'TECHAXIS_DEPLOYMENT_ROLE':'application_server', 'TECHAXIS_IDENTITY_MODE':'sampark_sso', 'TECHAXIS_SSO_AUTH_METHOD':'trusted_gateway', 'SCHEDULER_ENABLED':'false', 'SAMSUNG_PIPELINE_ENABLED':'false'}
for key, want in required.items():
    got = (v.get(key) or '').strip()
    if got.lower() != want:
        raise SystemExit(f'Stop: unexpected {key}; expected {want}.')
    print(f'{key}={got}')
peers = {p.strip() for p in (v.get('TECHAXIS_SSO_TRUSTED_GATEWAY_IPS') or '').split(',') if p.strip()}
if peers != {'107.108.92.69'}:
    raise SystemExit('Stop: trusted gateway list differs from the recorded gateway-only configuration. Ask the owner/security team to verify it; no automatic changes.')
for key in (*required, 'TECHAXIS_SSO_TRUSTED_GATEWAY_IPS', 'TECHAXIS_ADMIN_KNOX_IDS'):
    if key in os.environ and os.environ[key] != (v.get(key) or ''):
        raise SystemExit(f'Stop: shell environment overrides {key}; use a clean authorized shell.')
print('Trusted gateway: gateway-only configuration (network security still requires independent confirmation).')
print('TECHAXIS_ADMIN_KNOX_IDS=' + (v.get('TECHAXIS_ADMIN_KNOX_IDS') or ''))
PY
}

# Locate only the exact recorded Uvicorn command, owned by this user, in the correct cwd.
find_backend() {
  "$PY" - "$PY" "$BACKEND" "$HOST" "$PORT" <<'PY'
import os, sys
from pathlib import Path
py, cwd, host, port = sys.argv[1:]
want = [py, '-m', 'uvicorn', 'main:app', '--host', host, '--port', port, '--workers', '1', '--no-proxy-headers', '--log-level', 'info']
for p in Path('/proc').iterdir():
    if not p.name.isdigit(): continue
    try:
        if p.stat().st_uid != os.getuid(): continue
        args = (p/'cmdline').read_bytes().rstrip(b'\0').decode().split('\0')
        if args == want and os.path.realpath(p/'cwd') == os.path.realpath(cwd): print(p.name)
    except (OSError, UnicodeError): pass
PY
}

listener() { ss -H -ltnp "sport = :$PORT"; }
verify_target() {
  local pids sockets
  pids=$(find_backend); sockets=$(listener)
  if [[ "$pids" == *$'\n'* ]]; then echo 'Multiple matching backend processes; stop.' >&2; return 1; fi
  if [[ -n "$sockets" ]]; then
    [[ -n "$pids" && "$sockets" == *"$HOST:$PORT"* && "$sockets" == *"pid=$pids,"* && "$sockets" != *$'\n'* ]] || { echo 'Unexpected listener on port 18080; stop without killing anything.' >&2; return 1; }
  fi
  if [[ -n "$pids" ]]; then printf '%s\n' "$pids"; fi
}

restart_backend() {
  local old log new sockets i
  check_env
  old=$(verify_target)
  if [[ -n "$old" ]]; then
    echo "Stopping verified backend PID $old (SIGTERM)."
    kill -TERM "$old"
    for ((i=0;i<60;i++)); do
      [[ -z "$(find_backend)" ]] && break
      sleep 1
    done
    [[ -z "$(find_backend)" ]] || { echo 'Backend did not stop; no force kill or duplicate launch. Contact owner.'; return 1; }
  fi
  [[ -z "$(listener)" ]] || { echo 'Port still occupied; no duplicate launch.'; return 1; }
  cd "$BACKEND"
  log="$LOGDIR/backend_admin_test_$(date +%Y%m%d_%H%M%S)_$$.log"
  # Do not inherit the operation lock into the long-running backend.
  nohup "$PY" -m uvicorn main:app --host "$HOST" --port "$PORT" --workers 1 --no-proxy-headers --log-level info >"$log" 2>&1 </dev/null 9>&- &
  new=$!
  echo "Started PID $new; log: $log"
  for ((i=0;i<90;i++)); do
    if ! kill -0 "$new" 2>/dev/null; then echo "Backend exited; inspect $log and run rollback if this was an admin test."; return 1; fi
    sockets=$(listener)
    if [[ "$sockets" == *"$HOST:$PORT"* && "$sockets" == *"pid=$new,"* ]] && grep -q 'Application startup complete' "$log"; then
      printf '%s\n' "$sockets"
      echo 'Backend startup confirmed. Verify actual Sampark sessions separately.'
      return 0
    fi
    sleep 2
  done
  echo "Startup not confirmed. Inspect $log; do not start another process. Roll back if needed."
  return 1
}

case "$MODE" in
status)
  check_env
  p=$(verify_target)
  printf 'Matching backend PID: %s\n' "${p:-none}"
  listener
  [[ ! -e "$BACKUP" ]] || echo "Saved pre-test configuration: $BACKUP"
  ;;
enable)
  check_env
  p=$(verify_target)
  [[ -n "$p" && -n "$(listener)" ]] || { echo 'A healthy existing backend listener is required before enabling admins.'; exit 1; }
  [[ ! -e "$BACKUP" && ! -e "$EXPECTED" ]] || { echo 'Existing test backup found. Do not overwrite; use rollback or contact owner.'; exit 1; }
  cp -p -- "$ENVFILE" "$BACKUP"
  chmod 600 "$BACKUP"
  "$PY" - "$ENVFILE" "$EXPECTED" <<'PY'
import os, re, sys, tempfile
from pathlib import Path
from dotenv import dotenv_values
p, expected = map(Path, sys.argv[1:])
raw = p.read_bytes()
pattern = rb'(?m)^[ \t]*(?:export[ \t]+)?TECHAXIS_ADMIN_KNOX_IDS[ \t]*=[^\r\n]*'
if len(re.findall(pattern, raw)) > 1: raise SystemExit('Duplicate admin settings; stop.')
# Preserve any existing bootstrap admins and append the two approved test IDs.
old = dotenv_values(p, interpolate=False).get('TECHAXIS_ADMIN_KNOX_IDS') or ''
ids = list(dict.fromkeys([x.strip().lower() for x in old.split(',') if x.strip()] + ['s.vineet','konda.nikhil']))
if any(not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,127}', x) for x in ids): raise SystemExit('Invalid existing admin ID; stop.')
line = ('TECHAXIS_ADMIN_KNOX_IDS=' + ','.join(ids)).encode()
new, count = re.subn(pattern, lambda _: line, raw)
if not count: new = raw + (b'' if not raw or raw.endswith(b'\n') else b'\n') + line + b'\n'
with expected.open('xb') as f: f.write(new)
os.chmod(expected, 0o600)
fd, tmp = tempfile.mkstemp(prefix='.env.admin-test.', dir=p.parent)
try:
    with os.fdopen(fd,'wb') as f: f.write(new)
    os.chmod(tmp, 0o600)
    os.replace(tmp,p)
finally:
    if os.path.exists(tmp): os.unlink(tmp)
print('Temporary bootstrap admins configured:', ','.join(ids))
PY
  restart_backend
  ;;
rollback)
  [[ -f "$BACKUP" && -f "$EXPECTED" ]] || { echo 'No complete test backup; contact owner rather than guessing.'; exit 1; }
  # Do not undo unrelated configuration edits that occurred since the test.
  if ! cmp -s "$ENVFILE" "$EXPECTED" && ! cmp -s "$ENVFILE" "$BACKUP"; then
    echo 'Configuration changed since the test; automatic rollback stopped. Ask owner to reconcile only the admin setting.'; exit 1
  fi
  verify_target >/dev/null
  tmp=$(mktemp "$BACKEND/.env.rollback.XXXXXX")
  cp -- "$BACKUP" "$tmp"
  chmod 600 "$tmp"
  mv -f -- "$tmp" "$ENVFILE"
  echo 'Original configuration restored. Restarting only TechAXis backend.'
  restart_backend
  # Retain protected evidence, but allow another test after successful rollback.
  archive="$STATE/completed_$(date +%Y%m%d_%H%M%S)_$$"
  mkdir -m 700 "$archive"
  mv -- "$BACKUP" "$EXPECTED" "$archive/"
  echo 'Rollback completed. Reopen Sampark and verify normal access.'
  ;;
restart)
  restart_backend
  ;;
esac
