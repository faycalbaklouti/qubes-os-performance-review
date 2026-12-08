#!/bin/bash
# Lab only, runs as root inside the throwaway qube pb-qrx-1 (non-persistent root).
set -u
cat > /etc/qubes-rpc/test.Echo <<'X'
#!/bin/sh
echo test
X
chmod 755 /etc/qubes-rpc/test.Echo
command -v socat >/dev/null && echo "socat: $(command -v socat)" || echo "socat: missing"
command -v strace >/dev/null && echo "strace: present" || echo "strace: missing"
if command -v socat >/dev/null && ! [ -S /etc/qubes-rpc/test.Sock ]; then
  nohup socat UNIX-LISTEN:/etc/qubes-rpc/test.Sock,mode=0666,fork EXEC:"/bin/echo test" >/dev/null 2>&1 &
  sleep 1
fi
ls -la /etc/qubes-rpc/test.* | cut -c1-90
timeout 20 curl -sS -o /dev/null -w "net: http %{http_code} in %{time_total}s\n" https://mirrors.fedoraproject.org/ 2>&1 | head -2
rpm -q systemd bash pam | tr '\n' ' '; echo
grep -n "pam_systemd" /etc/pam.d/system-auth /etc/pam.d/postlogin 2>/dev/null
