import argparse, importlib.util, json, os, shutil, sqlite3, time, zipfile
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path('/data/AUTO/s.vineet/techaxis/releases/production')
NAMES = ('router.py', 'service.py')
DB_SUFFIXES = ('', '-wal', '-shm', '-journal')

def move_hunt_db(database, destination):
    if database.name != 'discovery_hunt.db':
        raise RuntimeError('Only discovery_hunt.db may be reset.')
    destination.mkdir(parents=True, exist_ok=True)
    for suffix in DB_SUFFIXES:
        source = database.with_name(database.name + suffix)
        if source.exists():
            source.rename(destination / source.name)

def restore_files(target, backup):
    for name in NAMES:
        temporary = target / (name + '.restore')
        shutil.copy2(backup / 'files' / name, temporary)
        os.replace(temporary, target / name)

def restore_database(database, backup):
    move_hunt_db(database, backup / ('failed_database_' + time.strftime('%Y%m%d_%H%M%S')))
    snapshot = backup / 'hunt_before_reset.db'
    if snapshot.is_file():
        shutil.copy2(snapshot, database)
        return
    for suffix in DB_SUFFIXES:
        saved = backup / 'original_database' / (database.name + suffix)
        if saved.exists():
            shutil.copy2(saved, database.with_name(database.name + suffix))

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('--reset-hunt-db', action='store_true')
    parser.add_argument('--rollback', type=Path)
    parser.add_argument('--restore-hunt-db', action='store_true')
    args = parser.parse_args()
    if args.restore_hunt_db and not args.rollback:
        parser.error('--restore-hunt-db requires --rollback')
    spec = importlib.util.spec_from_file_location('previous_deployer', Path.home() / 'deploy_hunt_backend_local.py')
    ops = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ops)
    backend = ROOT / 'backend'
    target = backend / 'news_scrapper/discovery_hunt'
    pids = ops.listeners()
    if len(pids) > 1 or (not pids and not args.rollback):
        raise RuntimeError('Expected one current backend; nothing changed.')
    pid = next(iter(pids)) if pids else None
    if pid:
        proc = Path(f'/proc/{pid}')
        if proc.stat().st_uid != os.getuid() or (proc / 'cwd').resolve() != backend.resolve():
            raise RuntimeError('Backend identity differs; nothing changed.')
        if any(line.rsplit('/', 1)[-1].endswith('.service') for line in (proc / 'cgroup').read_text().splitlines()):
            raise RuntimeError('Use the existing service manager; nothing changed.')
        argv = [part.decode() for part in (proc / 'cmdline').read_bytes().split(b'\0') if part]
        environment = dict(part.decode().split('=', 1) for part in (proc / 'environ').read_bytes().split(b'\0') if b'=' in part)
        if 'main:app' not in argv or not any('uvicorn' in part for part in argv):
            raise RuntimeError('Unexpected backend command; nothing changed.')
    else:
        saved = json.loads((args.rollback / 'launch.json').read_text())
        argv, environment = saved['argv'], saved['environment']
    if args.rollback:
        backup = args.rollback.resolve()
        metadata = json.loads((backup / 'launch.json').read_text())
        if metadata['target'] != str(target):
            raise RuntimeError('Rollback target mismatch.')
        database = Path(metadata['database'])
    else:
        payloads = {}
        with zipfile.ZipFile(Path.home() / 'techaxis-hunt-leaderboard-patch.zip') as packet:
            for item in packet.infolist():
                name = item.filename.replace('\\', '/')
                if name.endswith('/'):
                    continue
                if name not in NAMES or name in payloads:
                    raise RuntimeError('Expected only router.py and service.py; nothing changed.')
                payloads[name] = packet.read(item)
                compile(payloads[name], name, 'exec')
        if set(payloads) != set(NAMES):
            raise RuntimeError('Both Python files are required; nothing changed.')
        config = dotenv_values(backend / '.env')
        runtime = Path(environment.get('NEWSSCRAPPER_RUNTIME_DIR') or config['NEWSSCRAPPER_RUNTIME_DIR'])
        if not runtime.is_absolute():
            raise RuntimeError('Runtime must be an absolute path; nothing changed.')
        database = runtime / 'discovery_hunt/discovery_hunt.db'
        backup = ROOT / 'backups' / ('hunt_leaderboard_before_' + str(time.time_ns()))
        (backup / 'files').mkdir(parents=True, mode=0o700)
        for name in NAMES:
            shutil.copy2(target / name, backup / 'files' / name)
        shutil.copy2(backend / '.env', backup / 'env_reference')
        metadata = {'argv':argv, 'environment':environment, 'target':str(target),
                    'database':str(database), 'reset_requested':args.reset_hunt_db}
        (backup / 'launch.json').write_text(json.dumps(metadata))
    log = backup / ('backend_' + str(time.time_ns()) + '.log')
    with log.open('ab'):
        pass
    print('PATCH BACKUP:', backup, flush=True)
    if pid:
        ops.stop(pid)
    if ops.listeners():
        raise RuntimeError('Another backend took the port; nothing replaced.')
    reset_started = False
    try:
        if args.rollback:
            restore_files(target, backup)
            if args.restore_hunt_db:
                if not (backup / 'original_database').is_dir():
                    raise RuntimeError('No prior reset database was saved in this backup.')
                restore_database(database, backup)
        else:
            if args.reset_hunt_db:
                if database.is_file():
                    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as source:
                        with sqlite3.connect(backup / 'hunt_before_reset.db') as saved:
                            source.backup(saved)
                reset_started = True
                move_hunt_db(database, backup / 'original_database')
            for name, data in payloads.items():
                temporary = target / (name + '.patch')
                temporary.write_bytes(data)
                os.replace(temporary, target / name)
        ops.start(backend, argv, environment, log)
    except Exception:
        if args.rollback:
            raise
        if ops.listeners():
            raise RuntimeError('A backend is still running; automatic rollback paused. Backup: ' + str(backup))
        restore_files(target, backup)
        if reset_started:
            restore_database(database, backup)
        ops.start(backend, argv, environment, log)
        print('PREVIOUS FILES AND HUNT STATE RESTORED.', flush=True)
        raise
    print('ROLLBACK COMPLETE.' if args.rollback else 'LEADERBOARD PATCH INSTALLED; backend listening.')
    if args.reset_hunt_db and not args.rollback:
        print('Production discovery_hunt.db reset. Other databases and .env unchanged.')
    print('Backup:', backup)
    print('Rollback code only: /data/AUTO/s.vineet/techaxis/venv/bin/python -B ~/hunt_leaderboard_patch.py --rollback ' + str(backup))

if __name__ == '__main__':
    main()
