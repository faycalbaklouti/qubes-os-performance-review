#!/usr/bin/python3
"""Apply the proposed rpm2archive -n change to a qubes-core-admin-client tree
(cwd), including the test expectations."""


def sub(path, old, new, count=1):
    with open(path) as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w") as f:
        f.write(text.replace(old, new))


def patch_code():
  sub("qubesadmin/tools/qvm_template.py",
    """        with subprocess.Popen(['rpm2archive', "-"],""",
    """        # -n: plain tar output; by default rpm2archive gzip-compresses the
        # whole payload, which tar then has to decompress again
        with subprocess.Popen(['rpm2archive', '-n', '-'],""")
  sub("qubesadmin/tools/qvm_template.py",
    """                'tar', 'xz', '-C', target, f'.{PATH_PREFIX}/{name}/',""",
    """                'tar', 'x', '-C', target, f'.{PATH_PREFIX}/{name}/',""")
  sub("qubesadmin/tools/qvm_template_postprocess.py",
    """                ['rpm2archive', '-'],""",
    """                ['rpm2archive', '-n', '-'],""")
  sub("qubesadmin/tools/qvm_template_postprocess.py",
    """                    ['tar', 'xzSOf', '-', '--wildcards', '*/root.img.part.*'],""",
    """                    ['tar', 'xSOf', '-', '--wildcards', '*/root.img.part.*'],""")

if __name__ == "__main__":
    import sys
    if "--code" in sys.argv:
        patch_code()
    if "--tests" in sys.argv:
        import re
        for path in ("qubesadmin/tests/tools/qvm_template.py",
                     "qubesadmin/tests/tools/qvm_template_postprocess.py"):
            with open(path) as f:
                text = f.read()
            new = text.replace("mock.call(['rpm2archive', '-'],",
                               "mock.call(['rpm2archive', '-n', '-'],")
            new = new.replace("'tar', 'xz', '-C'", "'tar', 'x', '-C'")
            new = new.replace("['tar', 'xzSOf', '-'", "['tar', 'xSOf', '-'")
            new = new.replace("['rpm2archive', '-']",
                              "['rpm2archive', '-n', '-']")
            with open(path, "w") as f:
                f.write(new)
