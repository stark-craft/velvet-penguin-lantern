import json, os, re, shutil, signal, socket, subprocess, sys, time, zipfile
from pathlib import Path

BACKUP = Path('/data/AUTO/s.vineet/techaxis/releases/production/backups/hunt_before_deploy_20261218_132400_937493')
FILES = ['main.py', 'news_scrapper/application.py', 'news_scrapper/recommendation/router.py',
         'news_scrapper/discovery_hunt/__init__.py', 'news_scrapper/discovery_hunt/service.py',
         'news_scrapper/discovery_hunt/router.py']

def listeners():
    text = subprocess.check_output(['ss', '-ltnp', 'sport = :18080'], text=True)
    return set(map(int, re.findall(r'pid=(\d+)', text)))

def alive(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
    except FileNotFoundError:
        return False

def stop(pid):
    if alive(pid):
        os.kill(pid, signal.SIGTERM)
    until = time.monotonic() + 60
    while alive(pid) and time.monotonic() < until:
        time.sleep(.25)
    if alive(pid):
        raise RuntimeError('Backend did not stop gracefully; no force-kill performed.')

def restore(backend, backup, manifest):
    for item in manifest['files']:
        relative = item['path']
        if relative not in FILES + ['.env']:
            raise RuntimeError('Unexpected rollback path.')
        target = backend / relative
        if item['existed']:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + '.hunt-restore')
            shutil.copy2(backup / 'files' / relative, temporary)
            os.replace(temporary, target)
        else:
            target.unlink(missing_ok=True)

def start(backend, argv, environment, log):
    with log.open('ab') as output:
        child = subprocess.Popen(argv, cwd=backend, env=environment, stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
    print('Backend starting:', child.pid, '| Log:', log, flush=True)
    until = time.monotonic() + 180
    try:
        while time.monotonic() < until:
            if child.poll() is not None:
                raise RuntimeError('Backend startup failed; see ' + str(log))
            if child.pid in listeners():
                return
            time.sleep(.5)
        raise RuntimeError('Backend startup timed out; see ' + str(log))
    except Exception:
        if child.poll() is None:
            stop(child.pid)
        raise

def main():
    os.umask(0o077)
    manifest = json.loads((BACKUP / 'manifest.json').read_text())
    backend = Path(manifest['backend'])
    rollback = '--rollback' in sys.argv
    environment_file = BACKUP / 'launch_environment.json'
    pids = listeners()
    if len(pids) > 1 or (not rollback and not pids):
        raise RuntimeError('Expected one current backend; live files unchanged.')
    pid = next(iter(pids)) if pids else None
    if pid:
        proc = Path(f'/proc/{pid}')
        if proc.stat().st_uid != os.getuid() or (proc / 'cwd').resolve() != backend.resolve():
            raise RuntimeError('Backend identity differs; live files unchanged.')
        current_argv = [x.decode() for x in (proc / 'cmdline').read_bytes().split(b'\0') if x]
        if current_argv != manifest['argv']:
            raise RuntimeError('Backend launcher differs from backup; live files unchanged.')
        if any(line.rsplit('/', 1)[-1].endswith('.service') for line in (proc / 'cgroup').read_text().splitlines()):
            raise RuntimeError('Use the existing service manager for this managed backend; live files unchanged.')
        environment = dict(x.decode().split('=', 1) for x in (proc / 'environ').read_bytes().split(b'\0') if b'=' in x)
    else:
        environment = json.loads(environment_file.read_text())
    if not environment_file.exists():
        environment_file.write_text(json.dumps(environment))
    else:
        environment = json.loads(environment_file.read_text())
    # Ensure the saved recovery files exist before stopping the working server.
    for item in manifest['files']:
        if item['existed'] and not (BACKUP / 'files' / item['path']).is_file():
            raise RuntimeError('Incomplete baseline backup; live files unchanged.')
    payloads = {}
    if not rollback:
        with zipfile.ZipFile(Path.home() / 'techaxis-hunt-backend-local.zip') as packet:
            for entry in packet.infolist():
                name = entry.filename.replace('\\', '/')
                if name.endswith('/'):
                    continue
                if name not in FILES or name in payloads:
                    raise RuntimeError('Unexpected archive member; live files unchanged.')
                data = packet.read(entry)
                compile(data, name, 'exec')
                payloads[name] = data
        if set(payloads) != set(FILES):
            raise RuntimeError('Package must contain exactly the six backend files.')
    log = BACKUP / ('backend_' + ('rollback_' if rollback else 'install_') + time.strftime('%Y%m%d_%H%M%S') + '.log')
    with log.open('ab'):
        pass
    if pid:
        stop(pid)
    if listeners():
        raise RuntimeError('Another backend has taken the port; files unchanged.')
    try:
        if rollback:
            restore(backend, BACKUP, manifest)
        else:
            for relative, data in payloads.items():
                target = backend / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(target.name + '.hunt-new')
                temporary.write_bytes(data)
                os.replace(temporary, target)
            env = backend / '.env'
            lines = [line for line in env.read_text().splitlines()
                     if not re.match(r'^\s*(DISCOVERY_HUNT_ENABLED|DISCOVERY_HUNT_DEV_REPLAY)\s*=', line)]
            temporary = env.with_name('.env.hunt-new')
            temporary.write_text('\n'.join(lines) + '\nDISCOVERY_HUNT_ENABLED=false\nDISCOVERY_HUNT_DEV_REPLAY=false\n')
            os.replace(temporary, env)
        launch_environment = environment if rollback else {key: value for key, value in environment.items()
            if key not in {'DISCOVERY_HUNT_ENABLED', 'DISCOVERY_HUNT_DEV_REPLAY'}}
        start(backend, manifest['argv'], launch_environment, log)
    except Exception:
        if rollback:
            raise
        if listeners():
            raise RuntimeError('A backend is still listening; rollback paused. Baseline retained at ' + str(BACKUP))
        restore(backend, BACKUP, manifest)
        start(backend, manifest['argv'], environment, log)
        print('OLD BACKEND FILES AND ENV RESTORED. Failed deployment log:', log, flush=True)
        raise
    print('ROLLBACK COMPLETE — backend listening.' if rollback else 'HUNT BACKEND INSTALLED — backend listening; Hunt disabled pending activation.')
    print('Rollback baseline:', BACKUP)

if __name__ == '__main__':
    main()
