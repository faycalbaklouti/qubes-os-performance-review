`vm-systemd/mount-dirs.sh` ends with `systemctl daemon-reload` (line 50): at every qube boot, PID 1 reruns all generators and reloads all unit files while `local-fs.target` waits for `qubes-mount-dirs.service`. The reload came with custom-persist (91d312a), which then wrote runtime drop-ins for `home.mount` and `usr-local.mount`; since 0a8274b it only creates flag files, checked by `ConditionPathExists=` when these units start, after this service.

The reload runs before `usr-local.mount` and `qubes-bind-dirs.service`, so it never loaded units from `/usr/local` or bind-dirs. But it runs after `/rw` is mounted, so it also loaded unit files and drop-ins that a template links into `/rw`: such links need their own reload again, as on 4.2 (no reload there). Nothing in this repository creates them.

This replaces the line with `exit 0`: reloads requested by this package during a qube boot go from 1 to 0 (minimal-netvm and minimal-usbvm qubes still reload in `setup-minimal-vm`). `exit 0` stays: without systemd and with custom-persist the command before it fails, and `vm-init.d/qubes-core-early` checks the exit status.

Unit tests: the new `qubesagent/test_mount_dirs.py` runs the real `mount-dirs.sh` and `init/functions` with stub commands. On main, `test_00` and `test_01` fail (the stub `systemctl` gets `daemon-reload`); with this change all 3 pass, and `test_10` checks the exit status without systemd. Other `./run-tests` results and shellcheck are unchanged.

On Qubes 4.3 with Debian 13 and Fedora 44 test qubes, patched boots had no reload from `qubes-mount-dirs.service` and the same unit states as unpatched ones apart from `dev-disk-by*` units. With custom-persist, mounts and flags matched too. A template drop-in linked into `/rw` was applied only in unpatched boots.

4.3 is affected (same line at `mount-dirs.sh:40`); the commit cherry-picks cleanly onto release4.3, where the tests pass too.

#681 also edits `mount-dirs.sh` and `init/functions`, other open PRs the RPM spec: `git merge-tree` adds no conflict with any of them, and the new test passes merged with #681. Happy to rebase.

Written with AI assistance.
