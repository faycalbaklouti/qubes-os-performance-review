# all loaded units with state, sorted
systemctl list-units --all --no-legend --plain | awk '{print $1, $2, $3, $4}' | sort
