#!/usr/bin/python3
"""Adjust the TC_10 fixture: the scrypt mock's stdin must support the
awaited drain() and the transport write-buffer limits."""
PATH = "qubes/tests/backup.py"
with open(PATH) as f:
    t = f.read()
old = '''        scrypt = unittest.mock.Mock()
        scrypt.returncode = 1
'''
new = '''        scrypt = unittest.mock.Mock()
        scrypt.returncode = 1
        scrypt.stdin.drain = unittest.mock.AsyncMock()
        scrypt.stdin.transport.get_write_buffer_limits.return_value = (
            16384,
            65536,
        )
'''
assert t.count(old) == 1
with open(PATH, "w") as f:
    f.write(t.replace(old, new))
print("patched", PATH)
