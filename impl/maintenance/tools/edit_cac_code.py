#!/usr/bin/python3
"""qubes-core-admin-client: rpm2archive -n + plain tar (run in the repo root)"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


sub("qubesadmin/tools/qvm_template.py",
    """    with open(path, 'rb') as pkg_f:
        with subprocess.Popen(['rpm2archive', "-"],
                stdin=pkg_f,
                stdout=subprocess.PIPE) as rpm2archive:
            # `-D` is GNUism
            with subprocess.Popen([
                'tar', 'xz', '-C', target, f'.{PATH_PREFIX}/{name}/',
""",
    """    with open(path, 'rb') as pkg_f:
        # -n: without it, rpm2archive compresses the whole payload with gzip,
        # only for tar to decompress it again
        with subprocess.Popen(['rpm2archive', '-n', '-'],
                stdin=pkg_f,
                stdout=subprocess.PIPE) as rpm2archive:
            # `-D` is GNUism
            with subprocess.Popen([
                'tar', 'x', '-C', target, f'.{PATH_PREFIX}/{name}/',
""")

sub("qubesadmin/tools/qvm_template_postprocess.py",
    """            #    POSIX-required to sort matching files + tar preserves order)
            with subprocess.Popen(
                ['rpm2archive', '-'],
                stdin=pkg_f,
                stdout=subprocess.PIPE
            ) as rpm2archive:
                with subprocess.Popen(
                    ['tar', 'xzSOf', '-', '--wildcards', '*/root.img.part.*'],
""",
    """            #    POSIX-required to sort matching files + tar preserves order)
            # -n: uncompressed archive, gzip would only be undone by tar
            with subprocess.Popen(
                ['rpm2archive', '-n', '-'],
                stdin=pkg_f,
                stdout=subprocess.PIPE
            ) as rpm2archive:
                with subprocess.Popen(
                    ['tar', 'xSOf', '-', '--wildcards', '*/root.img.part.*'],
""")

sub("rpm_spec/qubes-core-admin-client.spec.in",
    """Requires:   qubes-rpm-oxide >= 0.2.3
""",
    """Requires:   qubes-rpm-oxide >= 0.2.3
# rpm2archive -n
Requires:   rpm >= 4.17
""")
