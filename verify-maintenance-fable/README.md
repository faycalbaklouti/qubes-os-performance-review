# verify-maintenance-fable: how to re-run

S=/srv/qubes-lab/runs/perf-broad-20261208/src, M=../maintenance. Make an unpatched and a patched copy first
(the copies were deleted after the runs):

    mkdir al-orig al-pat ca-orig ca-pat
    cp -r $S/qubes-core-admin-linux/vmupdate al-orig/; cp -r $S/qubes-core-admin-linux/vmupdate al-pat/
    (cd al-pat && patch -p1 < ../$M/proposed-vmupdate-progress-lines.diff)
    cp -r $S/qubes-core-admin/qubes ca-orig/; cp -r $S/qubes-core-admin/qubes ca-pat/
    (cd ca-pat && patch -p1 < ../$M/proposed-backup-bounded-buffer.diff && patch -p1 < ../$M/proposed-tarwriter-fastzero.diff)

Then, for T in al-orig al-pat (from inside $T, PYTHONPATH=.:$S/qubes-core-admin-client):

    python3 ../t_nan_e2e.py nan          # also: 13.0, inf, "x -Infinity"
    python3 ../t_progress.py trace 1     # seeds 1..4; compare the view-hash between trees
    python3 ../t_progress.py special nan inf

For T in ca-orig ca-pat:

    python3 $M/check_split.py $PWD/$T
    python3 t_split_err.py $PWD/$T
    (cd $T && python3 -m unittest qubes.tests.backup qubes.tests.tarwriter)
    python3 t_sparse.py $PWD/ca-orig $PWD/ca-pat

Standalone:

    python3 t_gui_inf.py $S/qubes-desktop-linux-manager/qui/updater/progress_page.py
    bash t_scrypt_hdr.sh                 # needs scrypt >= 1.3.2; uses about 1 GiB RAM for 4 s
