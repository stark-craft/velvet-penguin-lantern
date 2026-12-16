# Samsung TechAXis — temporary launch announcement

Standalone notice for the old Traxon HTTP address. Planned Sampark launch: 18 December 2026.

## Install on Traxon

1. Download this branch using GitHub Code > Download ZIP, or copy the two files individually.
2. Extract/copy legacy_landing.py and START_LEGACY_LANDING.bat directly into C:\TechAXis_Landing (not an extra nested ZIP directory).
3. In PowerShell check that the old IP is assigned and port 80 is available:

~~~powershell
Get-NetIPAddress -IPAddress 107.109.202.178
Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue
~~~

If there is a listener on port 80, identify it before proceeding; do not stop an unrelated process. If IP is absent, stop and verify network configuration.
4. Double-click START_LEGACY_LANDING.bat. It uses the existing C:\TechAXis_Worker\python_embed\python.exe and runs only this standalone notice. Keep its separate console open.
5. Open http://107.109.202.178/ locally and from another authorized employee PC. A firewall rule scoped to a previous executable may require approved IT action; do not disable the firewall.

No App_Portable restart, scheduler restart, Linux restart, worker configuration changes, or new packages required. Do not confuse this standalone Python process with the worker scheduler. To stop the announcement, close only its own console or press Ctrl+C in that console. After a PC restart, relaunch the notice if still needed. Do not replace this notice with an unverified redirect.

This branch contains only the deployment files and this README. It is a deployment-only snapshot; the engineering source and migration records remain on Phoenix. Do not merge this branch into Phoenix.
