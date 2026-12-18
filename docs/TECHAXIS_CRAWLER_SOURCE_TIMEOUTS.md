# Source timeout isolation — 18 December 2026

## Observed

User confirmed Worker startup after the scheduler-only Hunt import hotfix.
The running crawl then logged MediaNama and Storyboard18 robots.txt timeouts:
20 seconds per attempt, three attempts, followed by further feed/homepage attempts.
This is a per-publisher network availability problem; the log does not establish
whether the root cause is the publisher, company gateway, or routing. Samsung US
Newsroom's empty-feed fallback found 23 candidates and is functioning normally.

## Change

New SourceAvailabilityMiddleware is registered at downloader priority 90, ahead
of Scrapy's robots middleware (100). It keeps per-crawler host availability state.

- Internal robots requests: 8-second download timeout and no retry.
- A robots network failure, or robots HTTP error except 404/410, marks that host
  unavailable and returns an internal deny-all robots response. This avoids the
  normal robots download exception traceback and prevents unchecked crawling.
  Actual robots rules and normal 404/410 handling remain with Scrapy.
- Later queued requests to that host are skipped locally. Already in-flight
  downloads are not cancelled. Other hosts continue.
- Ordinary source/feed/listing discovery gets one retry rather than two.
  Optional guessed common-feed probes get an 8-second timeout and no retries.
- Article request defaults remain unchanged. After their normal retries are
  exhausted, handled network failures also isolate the affected host.
- One host warning and counters describe the failure. Other programming/security
  exceptions are not converted to ordinary network failures or silently hidden.
- State exists only in the current crawler process; the next crawl tries the
  host afresh. No permanent source removal, robots disablement, SSL changes,
  proxy bypass, or site-specific hardcoding.

This is bounded handling, not a repair for a remote network restriction. A source
that cannot be reached may contribute no articles to that run. Spider fallback
messages may still describe queued attempts; the middleware prevents those queued
requests from reaching a host already marked unavailable.

Settings: SOURCE_ROBOTS_TIMEOUT=8, SOURCE_DISCOVERY_RETRIES=1 in crawler settings.py.
These are Scrapy settings, not new .env switches. Existing command-line or request
settings retain their normal precedence except the explicit internal robots and
optional-probe bounds.

## Deployment (pending)

Copy these two files together from current Phoenix/local C:\scrappyV3 to the
matching paths under C:\TechAXis_Worker\backend after backing up the originals:

- news_scrapper/crawler/news_aggregator/middlewares.py
- news_scrapper/crawler/news_aggregator/settings.py

Prefer copying between crawl subprocesses. Each new Scrapy subprocess imports
these files on startup, so an already-running crawl does not change behavior;
no backend restart is required solely for this crawler patch. No new package
dependency, Linux deployment, frontend change, database mutation, or .env edit.
Rollback by restoring the backed-up pair before the next crawl subprocess starts.

## Verification

12 focused tests passed locally with Scrapy 2.20.0 and its real RobotsTxtMiddleware,
including failed robots fetch -> deny-all -> IgnoreRequest for the article,
timeouts/probe budgets, per-host isolation, healthy/missing robots behavior,
unknown exception propagation, and reset of host state on a fresh crawl. Existing
project test dependencies are not changed. No live publisher or Windows Worker
network probe was performed. User's installed Scrapy version was not supplied;
methods use standard downloader middleware signatures and request metadata.
