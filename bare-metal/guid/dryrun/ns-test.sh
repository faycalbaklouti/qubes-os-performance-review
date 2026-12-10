#!/bin/bash
# Dry run of nslaunch.sh (private mount namespace, bind mount over /usr/bin/qubes-guid, runuser with a copied
# environment) and detach.sh (setsid job, follow, exit status) in the dry-run container.
set -uo pipefail
dry() {
    echo "DRY $1 $2: ${*:3}"
}
indent() {
    printf '    %s\n' "${1//$'\n'/$'\n'    }"
}
id user > /dev/null 2>&1 || useradd -m user
cat > /usr/bin/qubes-guid << 'EOF'
#!/bin/sh
echo STOCK-GUID "$@"
EOF
chmod 755 /usr/bin/qubes-guid
mkdir -p /run/perf2bm-guid
cat > /run/perf2bm-guid/qubes-guid.patched << 'EOF'
#!/bin/sh
echo PATCHED-GUID uid=$(id -u) binds=$(grep -c " /usr/bin/qubes-guid " /proc/self/mountinfo) "$@"
EOF
chmod 755 /run/perf2bm-guid/qubes-guid.patched
env -i FOO=bar 'SPACE=a b' DISPLAY=:0 HOME=/home/user LANG=C.UTF-8 sleep 300 &
envpid=$!
sleep 0.5
uid=$(id -u user)
arm=/run/perf2bm-guid/qubes-guid.patched

out=$(bash /g/kit/dom0/nslaunch.sh "$arm" user "$envpid" /usr/bin/env 2>&1)
rc=$?
indent "$out"
want=$(printf 'DISPLAY=:0\nFOO=bar\nHOME=/home/user\nLANG=C.UTF-8\nSPACE=a b')
if [ "$rc" = 0 ] && [ "$(sort <<< "$out")" = "$want" ]; then r=PASS; else r=FAIL; fi
dry "$r" "nslaunch passes exactly the environment of ENVPID (spaces kept, nothing added)" "rc=$rc"

out=$(bash /g/kit/dom0/nslaunch.sh "$arm" user "$envpid" /usr/bin/id -u 2>&1)
if [ "$out" = "$uid" ]; then r=PASS; else r=FAIL; fi
dry "$r" "nslaunch runs the program as the user" "id -u gave '$out', user is $uid"

out=$(bash /g/kit/dom0/nslaunch.sh "$arm" user "$envpid" /usr/bin/qubes-guid -d 5 -N qube-a 2>&1)
if [ "$out" = "PATCHED-GUID uid=$uid binds=1 -d 5 -N qube-a" ]; then r=PASS; else r=FAIL; fi
dry "$r" "inside the namespace /usr/bin/qubes-guid is the arm, arguments kept" "$out"

outside=$(/usr/bin/qubes-guid -d 5)
binds=$(grep -c ' /usr/bin/qubes-guid ' /proc/self/mountinfo)
if [ "$outside" = "STOCK-GUID -d 5" ] && [ "$binds" = 0 ]; then r=PASS; else r=FAIL; fi
dry "$r" "outside the namespace /usr/bin/qubes-guid is unchanged and not bind-mounted" "outside: $outside; binds here: $binds"
kill "$envpid"

O=/tmp/perf2bm-guid/out
indent "$(bash /g/kit/dom0/detach.sh start t1 bash -c 'echo hello; sleep 1; echo bye; exit 3')"
out=$(bash /g/kit/dom0/detach.sh follow t1)
rc=$?
indent "$out"
if grep -q '^hello$' <<< "$out" && grep -q '^bye$' <<< "$out" && grep -q '^ENDED t1 rc=3$' <<< "$out" && [ "$rc" = 1 ]; then r=PASS; else r=FAIL; fi
dry "$r" "detach.sh start + follow (log, exit status 3 reported, follow fails)" "follow rc=$rc"
out=$(bash /g/kit/dom0/detach.sh follow t1)
if grep -q '^ENDED t1 rc=3$' <<< "$out"; then r=PASS; else r=FAIL; fi
dry "$r" "detach.sh follow again after the job ended (re-attach)" "$(tail -1 <<< "$out")"
dry INFO "detach.sh files" "$(find "$O" -maxdepth 1 -type f -printf '%f ')"
