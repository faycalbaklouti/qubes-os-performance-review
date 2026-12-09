`rpm2archive` writes a gzip-compressed tar unless it is given `-n`, and both template pipelines undo that right away with tar's `z` flag: `extract_rpm()` (`qubesadmin/tools/qvm_template.py:844-852`) and `import_root_img()` (`qubesadmin/tools/qvm_template_postprocess.py:103-112`). Both stream the whole payload (5.9 GB for the current debian-13-xfce template), so every `qvm-template install`, `reinstall`, `upgrade` and `downgrade` compresses it twice only to decompress it again.

This passes `-n` to both `rpm2archive` calls and drops `z` from both tar calls. tar reads the same members with the same filters, and the package verification before extraction is not touched. `-n` exists since rpm 4.17, so the spec now requires that.

Evidence:
- Unit tests: `test_003_import_root_img_tar_uncompressed` (new) runs the real `rpm2archive` and tar pipeline on a test RPM and checks that the stream is a plain tar; it fails on main (gzip magic) and passes here. `test_010`/`test_011` only get the new command lines. CI test job and pylint: no new failures.
- Measured on a shared x86 server (not in a qube), Fedora 41's rpm 4.20.1 and tar 1.35, the debian-13-xfce template RPM, 4 repeats of 5 interleaved runs, range of the repeats' medians: CPU time of rpm2archive and tar in `extract_rpm()` 136-154 s -> 8.9-9.9 s, in `import_root_img()` 170-182 s -> 38.5-45.3 s; the image was hashed, not written to a pool. Extracted files and root.img are byte-identical.
- `rpm2archive -n` gives the same tar listing on every distro this package is built for (Fedora 41, 43, 44, 45, Debian 12, 13, forky, Ubuntu 24.04, Arch).
- Qubes OS 4.3.2 dom0 (nested test system), this commit's tool changes cherry-picked onto its python3-qubesadmin 4.3.36: installing debian-13-minimal ran `rpm2archive -n -` twice, with the same root volume sha256 as the stock tools; the template boots.

4.3 is affected; the commit cherry-picks cleanly onto release4.3, where the touched tests pass.

No open PR gets a new conflict (`git merge-tree`), but draft #409 copies `extract_rpm()` into `qubesadmin/templates.py`; whichever lands second needs the same change there, which I'm happy to do.

Written with AI assistance.
