set -u
echo "-- /usr/bin/X now"; ls -l /usr/bin/X; stat -c 'mtime %y  ctime %z' /usr/bin/X
echo "-- owners and the link target each package records"
rpm -qf /usr/bin/X
for p in $(rpm -qf /usr/bin/X); do rpm -q --qf '[%{FILENAMES} -> %{FILELINKTOS}\n]' "$p" | grep '^/usr/bin/X ' | sed "s|^|$p: |"; done
echo "-- rpm -V of each owner"; for p in $(rpm -qf /usr/bin/X); do echo "$p:"; rpm -V "$p"; done
echo "-- install time of the owners"; rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE} installed %{INSTALLTIME:date}\n' $(rpm -qf /usr/bin/X)
