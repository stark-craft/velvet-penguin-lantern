"""Isolated HTTP load test of the deployed Discovery Hunt router and store.

No production .env reads, no live HTTP requests, no fake live participants.
Run on Linux using the deployed Python environment; standard-library client.
"""
import argparse
import asyncio
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import random
import secrets
import shutil
import socket
import subprocess
import sys
import time
import types

BASE = '/viewer/discovery-hunt'
SHARE = 'a' * 32
HOOKS = {'preferences_saved', 'personalized_feed', 'story_followed'}


def serve(backend, run, candidate=None):
    # Avoid eager application/package imports and production dotenv loading.
    # Only these explicit test boundaries are substituted; router/service,
    # identity validation, rate limiter and SQLite code are deployed source.
    sys.path.insert(0, str(backend))
    for name in ('news_scrapper', 'news_scrapper.recommendation', 'core'):
        package = types.ModuleType(name)
        package.__path__ = [str(backend.joinpath(*name.split('.')))]
        sys.modules[name] = package
    settings = types.ModuleType('core.settings')
    settings.NEWS_RUNTIME_DIR = run / 'runtime'
    sys.modules['core.settings'] = settings
    os.environ.update(NEWSSCRAPPER_ENV='production', TECHAXIS_IDENTITY_MODE='sampark_sso',
                      TECHAXIS_SSO_AUTH_METHOD='signed_assertion', DISCOVERY_HUNT_ENABLED='true',
                      DISCOVERY_HUNT_DEV_REPLAY='false',
                      DISCOVERY_HUNT_START_AT=datetime.now(timezone.utc).isoformat())
    from fastapi import FastAPI, Request, Response, HTTPException
    import uvicorn
    if candidate is not None:
        # Substitute only the Hunt service in this isolated subprocess. Never
        # overwrite the deployed backend or modify its import path on disk.
        name = 'news_scrapper.discovery_hunt.service'
        spec = importlib.util.spec_from_file_location(name, candidate)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    from news_scrapper.discovery_hunt import router as api
    from news_scrapper.discovery_hunt.service import configured_window, store_for, record_best_effort
    from news_scrapper.recommendation.knox_identity import resolve_knox_id, knox_principal

    app_module = types.ModuleType('news_scrapper.application')
    def read_shared_article(request, response, share_id, *, workspace):
        resolve_knox_id(request)
        if share_id != SHARE or workspace != 'all-news':
            raise HTTPException(404)
        return {'share_id': SHARE, 'title': 'Synthetic article'}
    app_module.read_shared_article = read_shared_article
    sys.modules['news_scrapper.application'] = app_module
    store = store_for(configured_window())
    expected = run / 'runtime/discovery_hunt/discovery_hunt.db'
    if store.path.resolve() != expected.resolve() or expected.exists():
        raise RuntimeError('Expected a new, isolated Hunt database')
    # Seed historical completions to exercise the actual leaderboard SQL.
    with store.transaction() as db:
        now = int(time.time() * 1000)
        db.executemany('INSERT INTO participants(knox_id,status,offered_at,started_at,ended_at,step) VALUES(?,?,?,?,?,5)',
                       ((f'load.seed.{i}', 'completed', now-120000, now-120000, now-120000+i+1000)
                        for i in range(int(os.environ['HUNT_LOAD_SEED']))))

    app = FastAPI()
    app.include_router(api.router)

    @app.get('/health')
    def health():
        return {'isolated': True}

    @app.post('/test-hook')
    def hook(request: Request, response: Response, payload: dict):
        employee, window = api._context(request, response, mutation=True)
        event = payload.get('event')
        if not window or event not in HOOKS:
            raise HTTPException(422)
        request.state.knox_id = employee
        request.state.private_viewer_key = knox_principal(employee)
        record_best_effort(request, event, article_key='synthetic-article')
        return {'ok': True}

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        sock.listen(2048)
        (run / 'port').write_text(str(sock.getsockname()[1]))
        uvicorn.Server(uvicorn.Config(app, workers=1, proxy_headers=False,
                                      access_log=False, log_level='warning')).run(sockets=[sock])


class Client:
    def __init__(self, port, secret, user, samples, statuses):
        self.port, self.secret, self.user = port, secret, user
        self.samples, self.statuses = samples, statuses
        self.reader = self.writer = None

    async def close(self):
        if self.writer:
            self.writer.close()
            try:
                await self.writer.wait_closed()
            except OSError:
                pass
            self.reader = self.writer = None

    async def request(self, path, payload=None):
        started = time.perf_counter()
        status = 'transport_error'
        async def exchange():
            nonlocal status
            if self.writer is None or self.writer.is_closing() or self.reader.at_eof():
                await self.close()
                self.reader, self.writer = await asyncio.open_connection('127.0.0.1', self.port)
            stamp = str(int(time.time()))
            sig = hmac.new(self.secret.encode(), f'techaxis-sso-v1\n{self.user}\n{stamp}'.encode(), hashlib.sha256).hexdigest()
            body = b'' if payload is None else json.dumps(payload).encode()
            method = 'GET' if payload is None else 'POST'
            headers = (f'{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n'
                       f'x-techaxis-knox-id: {self.user}\r\nx-techaxis-sso-timestamp: {stamp}\r\n'
                       f'x-techaxis-sso-signature: {sig}\r\nContent-Type: application/json\r\n'
                       f'Content-Length: {len(body)}\r\nConnection: keep-alive\r\n\r\n').encode()
            self.writer.write(headers + body)
            await self.writer.drain()
            head = (await self.reader.readuntil(b'\r\n\r\n')).decode('iso-8859-1').split('\r\n')
            status = head[0].split()[1]
            fields = {line.split(':', 1)[0].lower(): line.split(':', 1)[1].strip() for line in head[1:] if ':' in line}
            data = await self.reader.readexactly(int(fields['content-length']))
            if fields.get('connection') == 'close':
                await self.close()
            if status != '200':
                raise RuntimeError(f'HTTP {status} at {path}')
            return json.loads(data)
        try:
            return await asyncio.wait_for(exchange(), timeout=15)
        finally:
            self.samples.append((path, 1000 * (time.perf_counter() - started)))
            self.statuses[status] += 1


def percentile(values, p):
    ordered = sorted(values)
    return round(ordered[max(0, min(len(ordered)-1, int((len(ordered)-1)*p + .999999)))], 1) if ordered else 0


async def stage(port, secret, count, index, think):
    samples, statuses, errors = [], Counter(), Counter()
    begin = time.perf_counter()
    async def player(i):
        user = f'load.stage{index}.{i}'
        client = Client(port, secret, user, samples, statuses)
        rng = random.Random(index*100000+i)
        async def action(event, **extra):
            return await client.request(BASE+'/action', {'action': event, **extra})
        async def hook(event):
            await client.request('/test-hook', {'event': event})
        async def pause():
            # Model independent user think time and an interleaved progress poll.
            if think:
                await asyncio.sleep(think * rng.uniform(.75, 1.25))
            await client.request(BASE)
        def check(state, step, status='playing'):
            if not state.get('available') or state.get('step') != step or state.get('status') != status:
                raise RuntimeError(f'Progress mismatch at step {step}')
        try:
            await asyncio.sleep(rng.uniform(0, 1))  # launch burst in one second
            offered = await client.request(BASE+'/open', {})
            if not offered.get('show_intro'):
                raise RuntimeError('Missing welcome')
            check(await action('start'), 0)
            await pause()
            await hook('preferences_saved')
            await hook('personalized_feed')
            check(await client.request(BASE), 1)
            await pause()
            check(await action('research_visited'), 2)
            await pause()
            await hook('story_followed')
            check(await client.request(BASE), 3)
            await pause()
            check(await action('knox_launch', share_id=SHARE), 4)
            await pause()
            check(await action('sri_d_visited'), 5, 'completed')
            board = await client.request(BASE+'/leaderboard')
            rows = board.get('items', [])
            if len(rows)>11 or sum(row.get('is_you', False) and row.get('knox_id') == user for row in rows)!=1:
                raise RuntimeError('Leaderboard mismatch')
            return True
        except Exception as error:
            errors[str(error) or type(error).__name__] += 1
            return False
        finally:
            await client.close()
    completed = sum(await asyncio.gather(*(player(i) for i in range(count))))
    elapsed = time.perf_counter()-begin
    values = [ms for _,ms in samples]
    report = {'concurrent_players': count, 'completed': completed, 'requests': len(values),
              'seconds': round(elapsed,2), 'requests_per_second': round(len(values)/elapsed,2),
              'p50_ms': percentile(values,.5), 'p95_ms': percentile(values,.95),
              'p99_ms': percentile(values,.99), 'max_ms': round(max(values, default=0),1),
              'http_statuses': dict(statuses), 'errors': dict(errors),
              'endpoint_p95_ms': {path:percentile([ms for p,ms in samples if p==path],.95)
                                  for path in sorted({p for p,_ in samples})}}
    report['reliable'] = completed == count and statuses.get('200',0)==len(values) and not errors
    report['successful_requests_per_second'] = round(statuses.get('200',0)/elapsed,2)
    report['passed'] = report['reliable'] and report['p95_ms']<=500 and report['p99_ms']<=2000 and max(report['endpoint_p95_ms'].values(),default=0)<=500
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, default=Path.home()/'techaxis-hunt-loadtests')
    parser.add_argument('--levels', default='25,50,100,200,400')
    parser.add_argument('--think-seconds', type=float, default=2)
    parser.add_argument('--seed-completed', type=int, default=1000)
    parser.add_argument('--rounds', type=int, default=1, help='Consecutive fresh cohorts at each level')
    parser.add_argument('--stop-on', choices=('latency', 'error'), default='latency',
                        help='error: continue beyond latency targets until an HTTP/flow failure')
    parser.add_argument('--hunt-service', type=Path, help='Candidate service.py for isolated A/B benchmark')
    parser.add_argument('--serve', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.version_info < (3, 9):
        parser.error('Python 3.9 or later is required for the test client')
    backend = args.backend.resolve()
    if args.serve:
        return serve(backend, args.serve.resolve(), args.hunt_service)
    levels = [int(v) for v in args.levels.split(',')]
    if not levels or levels != sorted(set(levels)) or min(levels)<1 or max(levels)>2000:
        parser.error('levels must be increasing distinct counts from 1 to 2000')
    if not 0<=args.think_seconds<=30 or not 0<=args.seed_completed<=100000 or not 1<=args.rounds<=10:
        parser.error('invalid think time or seed count')
    if not (backend/'news_scrapper/discovery_hunt/service.py').is_file():
        parser.error('deployed Hunt service not found')
    # Avoid mistaking the benchmark client's inherited descriptor cap for the
    # application limit. Only this process and its child inherit this change.
    if sys.platform.startswith('linux'):
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        needed = max(levels) + 128
        if soft != resource.RLIM_INFINITY and soft < needed:
            if hard != resource.RLIM_INFINITY and hard < needed:
                parser.error(f'file descriptor hard limit {hard} is below test requirement {needed}; lower max level')
            resource.setrlimit(resource.RLIMIT_NOFILE, (needed, hard))
    os.umask(0o077)
    run = (args.output_dir / ('run-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3))).resolve()
    # Never put load-test state into a production backend tree.
    if run.is_relative_to(backend):
        parser.error('output directory must be outside the backend')
    run.mkdir(parents=True, exist_ok=False)
    deployed = backend/'news_scrapper/discovery_hunt/service.py'
    service_source = args.hunt_service.resolve() if args.hunt_service else deployed
    if not service_source.is_file():
        parser.error('Hunt service source not found')
    service_hash = hashlib.sha256(service_source.read_bytes()).hexdigest()
    child_args = []
    if args.hunt_service:
        pinned = run/'candidate_service.py'
        shutil.copy2(service_source, pinned)
        service_hash = hashlib.sha256(pinned.read_bytes()).hexdigest()
        child_args = ['--hunt-service', str(pinned)]
    secret = secrets.token_hex(32)
    env = {k:v for k,v in os.environ.items() if not k.startswith(('TECHAXIS_', 'DISCOVERY_HUNT_', 'NEWSSCRAPPER_', 'PYTHONPATH'))}
    env.update(TECHAXIS_SSO_ASSERTION_SECRET=secret, HUNT_LOAD_SEED=str(args.seed_completed))
    results = []
    stop_key = 'reliable' if args.stop_on == 'error' else 'passed'
    stop_reason = 'maximum configured level reached'
    print('Isolated test directory:', run, flush=True)
    print('Hunt service:', 'candidate' if args.hunt_service else 'deployed', service_hash, flush=True)
    with (run/'server.log').open('wb') as log:
        child = subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--backend',str(backend),'--serve',str(run),*child_args], cwd=run, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            import urllib.request
            for _ in range(150):
                if child.poll() is not None:
                    raise RuntimeError('Test service exited; see server.log')
                try:
                    port = int((run/'port').read_text())
                    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f'http://127.0.0.1:{port}/health', timeout=1) as response:
                        if json.load(response).get('isolated'):
                            break
                except (OSError, ValueError):
                    time.sleep(.2)
            else:
                raise RuntimeError('Test service did not become ready')
            for index,count in enumerate(levels):
                for round_index in range(args.rounds):
                    print(f'Testing {count} simultaneous players (round {round_index+1}/{args.rounds})...', flush=True)
                    result = asyncio.run(stage(port,secret,count,index*args.rounds+round_index,args.think_seconds))
                    result['round'] = round_index+1
                    results.append(result)
                    (run/'report.json').write_text(json.dumps({'scope':'isolated Hunt API and DB; synthetic product hooks and share lookup','service_variant':'candidate' if args.hunt_service else 'deployed','service_sha256':service_hash,'seeded_completions':args.seed_completed,'think_seconds':args.think_seconds,'rounds_per_level':args.rounds,'stop_on':args.stop_on,'results':results}, indent=2))
                    with (run/'report.csv').open('w', newline='', encoding='utf-8') as csv_file:
                        fields = ('concurrent_players', 'round', 'completed', 'requests', 'seconds',
                                  'requests_per_second', 'successful_requests_per_second', 'p50_ms',
                                  'p95_ms', 'p99_ms', 'max_ms', 'passed', 'reliable', 'http_statuses', 'errors')
                        writer = csv.DictWriter(csv_file, fieldnames=fields, extrasaction='ignore')
                        writer.writeheader()
                        writer.writerows(results)
                    print(json.dumps(result), flush=True)
                    if not result[stop_key]:
                        break
                if not result[stop_key]:
                    stop_reason = f'{count} players: ' + ('HTTP or flow failure' if not result['reliable'] else 'latency target missed')
                    print('Stopping ramp:', stop_reason, flush=True)
                    break
                time.sleep(2)
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill(); child.wait()
    passing = [count for count in levels if sum(r['passed'] for r in results if r['concurrent_players']==count)==args.rounds]
    reliable = [count for count in levels if sum(r['reliable'] for r in results if r['concurrent_players']==count)==args.rounds]
    print('Largest passing stage:', max(passing, default=0), flush=True)
    print('Largest error-free stage:', max(reliable, default=0), flush=True)
    print('Stop reason:', stop_reason, flush=True)
    print('Report:',run/'report.json', flush=True)
    print('CSV:',run/'report.csv', flush=True)


if __name__ == '__main__':
    main()
