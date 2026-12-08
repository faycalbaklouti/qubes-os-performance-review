import sys

path = sys.argv[1]
s = open(path).read()
old = '''# Applications started from dom0 wait for the qrexec fork server socket
# (qubes.WaitForSession), so start the server now instead of in the
# autostart processing below (its entry has NotShowIn=X-QUBES). It forks
# into background once the socket is ready.
'''
new = '''# Applications started from dom0 wait for the qrexec fork server socket
# (qubes.WaitForSession), so start the server now instead of in the
# autostart processing below (its entry has NotShowIn=X-QUBES). It forks
# into background once the socket is ready; do not capture its output
# ($(...) or a pipe), the background process keeps stdout/stderr open.
'''
assert s.count(old) == 1
open(path, 'w').write(s.replace(old, new))
