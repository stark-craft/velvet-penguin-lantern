# Stage 8 — article links and Knox Messenger sharing

## Local private employee import

Save the real directory as C:\scrappyV3\names.xlsx, sheet Sheet1,
with text columns Name and ID. IDs must contain only ASCII letters,
digits, dot, underscore, or hyphen (first character alphanumeric).
Duplicate IDs with matching names are deduplicated; conflicting duplicate
IDs, missing data and malformed rows reject the entire import.
Do not commit or upload the real employee file or the generated database.
The root names.xlsx and runtime directory are ignored by Git.

From repository root and the existing venv, preferably with backend stopped:

    python -m news_scrapper.employee_directory --excel C:\scrappyV3\names.xlsx --runtime news_scrapper/runtime

The import reports only employee and duplicate counts. It replaces the
directory in one SQLite transaction (employee_directory.db). Reimport to
refresh the directory, preserving no obsolete employee records in the
active table. File backup/deletion must follow corporate policy.

Enable only after confirming the application and directory endpoint are
restricted to the approved corporate intranet:

    TECHAXIS_DIRECTORY_ENABLED=true

The current browser cookie is pseudonymous, not authenticated Knox SSO.
Do not expose this directory to a public network. The feature switch
disables colleague search without disabling article copy. Search uses
bounded POST bodies, 2-character minimum, 20 results, IP rate limiting,
no-store responses, and an in-process normalized token index refreshed
from SQLite. No search query or selected recipient is written by the
application to activity/analytics/recommendation/history stores. Ordinary
request-path access logs may exist; Knox, browser or infrastructure logs
are outside this feature's control. Selected names are never sent to
the translation or summarization services by the share dialog.

## Sharing behavior

- The existing dossier header gets Share when a retained SQLite article
  has a share_id. This includes normal All News, For You, Search and
  Samsung archived news. Authored documents, research items and old
  saved snapshots lacking a share_id are excluded from this release.
- The nested native dialog uses light/dark styling and separate keyboard
  focus. Copy link uses the deployed page origin; a localhost link works
  only on the originating machine. Copy supports the HTTP LAN fallback.
- Select up to 20 directory recipients. The exact external URI is
  knoxim://tony.stark;steve.rogers (synthetic example). It is constructed
  only in browser memory, launched by a genuine user click, and never
  posted to the backend. If clipboard permission consumes user activation,
  a second Open Knox Messenger click is offered. The browser may show
  a protocol confirmation or refuse launch. No automatic message sending.
- Deep link: /sampark/all-news?article=<share_id>. Regional-only Samsung
  news redirects to /sampark/samsung-news?article=<share_id>. The resolver
  uses indexed SQLite ID lookup, current viewer hidden state, global
  rejection rules, shared audience eligibility and regional classification.
  It returns a reader projection, not a raw article body. Share IDs grant
  no additional access. The recipient uses their own reactions and follow
  state. The link expires when the article no longer exists in retained
  briefings. Extended shared-content retention is not yet implemented.

## Acceptance

    python -m unittest discover -s tests -p "test_employee_directory.py" -v
    cd news-ui
    node --test tests/articleSharing.test.js
    npm run build

Use dummy employees for initial validation. Test copy in HTTP Edge and
the deployed portal, selection/removal, invalid ID handling, one/two Knox
recipients, browser confirmation, manual paste, opening a link from
another browser, archive-only articles, expired/hidden articles, regional
redirection, and recipient-specific reactions. Check Escape closes sharing
before the underlying article. Do not consider external protocol launch
verified until tested on the managed Samsung workstation.
