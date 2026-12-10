# Kit history

Changes to the kit after it was built and dry-run. The originals are in `../bm-run/kit-orig/`, the full diff is
`../bm-run/KIT-CHANGES.diff`, and `../RESULTS.md` ("Kit changes made during the run") gives the evidence for each.

| UTC, 2026-12-10 | File | Change | Why |
|---|---|---|---|
| 13:53 | `qube/swap-driver.sh`, `qube/restore.sh` | `umount -l` | On real Qubes the running Xorg keeps the bind-mounted driver busy, so a plain `umount` failed at the second swap. |
| 13:53 | `dom0/wincheck.sh` | also writes `d0visible.py`'s `VISIBLE` line for the dom0-resized terminal | `analyze.py` judges that row from that line, which was never written. |
| 14:59 | `qube/clients.sh` | window-check terminal 80x24 | At 100x30 xfwm4 maximized it on a 1024x768 screen, so the dom0 resize did nothing. |
| 14:59 | `analyze.py` | `colours:(.+)` | `d0check.py` writes the colour list with spaces, so a two-colour tray icon read as one colour. |
| 15:34 | `analyze.py` | "SPEED-UP SHOWN" now also needs a passing window check; otherwise it prints "SPEED-UP NOT CLAIMED" with the reason | `TEST-PLAN.md`'s claim rule has five gates and the code checked four (found in review). |
| 16:07 | `dom0/preflight.sh` | reports the dom0 screen saver: its processes matched on the full command line (`pgrep -f`), `xfce4-screensaver-command --query` through the session bus, logind `LockedHint`, `xset q`; also reads xfwm4's `use_compositing` and `unredirect_overlays` through the session bus | The lane's own check used `pgrep` without `-f`, which can't match process names Linux cuts to 15 characters (`xfce4-screensav`), so it missed the active screen saver (found in review); xfconf-query had failed without the session bus. First run on the host at 16:35 UTC: it reported the active screen saver. |

After the analyze.py changes the kit's synthetic test passes (`../bm-run/synthetic-recheck`), and on the bare-metal
results `analyze.py` prints "SPEED-UP NOT CLAIMED" because the window check is FAIL there. The preflight.sh change
passes `bash -n` and shellcheck, and on its first run on the host (16:35 UTC) it reported the active screen saver.
