# Evaluate the autostart decision of app-menu/qubes-session-autostart for
# print-applet.desktop with the drop-ins of a qubes-core-agent-linux tree.
# Usage: print_applet_check.py REPO DROPINS_DIR ENTRY_PATH MERGED_OUT
import importlib.machinery
import importlib.util
import os
import sys

repo, dropins_dir, entry_path, merged_out = sys.argv[1:5]
sys.path.insert(0, repo)
loader = importlib.machinery.SourceFileLoader(
    "qubes_session_autostart",
    os.path.join(repo, "app-menu", "qubes-session-autostart"))
spec = importlib.util.spec_from_loader(loader.name, loader)
autostart = importlib.util.module_from_spec(spec)
loader.exec_module(autostart)
from qubesagent.xdg import find_dropins, load_desktop_entry_with_dropins, \
    ini_to_string

# Only the qubes-service flag differs between the two cases below; every other
# path is looked up for real.
existing_flags = set()
real_check = autostart.check_file_existence


def check_file_existence(path):
    if path.startswith("/run/qubes-service/"):
        return path in existing_flags
    return real_check(path)


autostart.check_file_existence = check_file_existence

# arguments of qubes-session for an AppVM
environments = ["QUBES", "X-QUBES", "X-AppVM", "X-NonUpdateableVM"]
dropins = find_dropins(entry_path, dropins_dir)
entry = load_desktop_entry_with_dropins(entry_path, dropins)
print("drop-ins found:", dropins)
print("merged AutostartCondition:", entry.get("AutostartCondition", list=True))
print("merged Exec:", entry.getExec())
for flags, label in ((set(), "cups service off"),
                     ({"/run/qubes-service/cups"}, "cups service on ")):
    existing_flags.clear()
    existing_flags.update(flags)
    print("RESULT %s: applet started = %s" % (
        label, autostart.entry_should_be_started(entry, environments)))
with open(merged_out, "w") as f:
    f.write(ini_to_string(entry))
