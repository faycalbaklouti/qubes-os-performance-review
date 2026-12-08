#!/usr/bin/env python3
"""Read-only live check in the lab dom0 (piped over stdin, nothing written to
disk, no installed file replaced, the session's widgets are not touched).

Runs the INSTALLED widget code and the PATCHED code side by side, headless:
Gtk.StatusIcon is replaced by a stub (nothing appears in the tray),
Gtk.Application.register() and notifications are stubbed (no D-Bus name is
taken), timers are captured instead of started. Only Admin API reads are made;
QubesLocal.qubesd_call is wrapped to count them.

1. qui-disk-space: installed 4.3.26 vs patched (3 commits): calls per tick,
   and identical results (pools, warnings, checked qubes) with the warning
   levels lowered to 2 % in both, so that the lists are not empty.
2. core-admin-client B2 (fill-only-empty variant, adapted to 4.3.36 where the
   list is called _vm_list): CurrentState calls after connection-established,
   and states compared with a direct admin.vm.CurrentState.
3. qui-domains: installed decorators vs the same file with the B1 change
   applied: startup calls, and the displayed tooltip of every halted row.
"""
import asyncio
import collections
import sys
import time
import types

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, GObject, Gtk  # noqa: E402

import qubesadmin  # noqa: E402
import qubesadmin.app  # noqa: E402
import qubesadmin.events  # noqa: E402

PATCHED_DISK_SPACE = '# pylint: disable=wrong-import-position,import-error\n\n# Must be imported before creating threads\nfrom .gtk3_xwayland_menu_dismisser import (\n    get_fullscreen_window_hack,\n)  # isort:skip\n\nimport asyncio\nimport logging\nimport sys\nimport subprocess\nfrom typing import List\n\nimport gi\n\ngi.require_version("Gtk", "3.0")  # isort:skip\nfrom gi.repository import Gtk, GObject, Gio, GLib  # isort:skip\n\ntry:\n    from gi.events import GLibEventLoopPolicy\n\n    asyncio.set_event_loop_policy(GLibEventLoopPolicy())\nexcept ImportError:\n    import gbulb\n\n    gbulb.install()\n\nfrom qubesadmin import Qubes\nimport qubesadmin.events\nfrom qubesadmin.utils import size_to_human\nfrom qubesadmin import exc\nfrom qubesadmin.storage import Pool\n\nimport qui.utils\n\nimport gettext\n\nt = gettext.translation("desktop-linux-manager", fallback=True)\n_ = t.gettext\n\nlogger = logging.getLogger("qui-disk-space")\n\n# TODO: add configurable warning levels\nWARN_LEVEL = 0.9\nURGENT_WARN_LEVEL = 0.95\n\n\nclass VMUsage:\n    def __init__(self, vm):\n        self.vm = vm\n        self.problem_volumes = {}\n\n        self.check_usage()\n\n    def check_usage(self):\n        self.problem_volumes = {}\n        volumes_to_check = ["private"]\n        if not hasattr(self.vm, "template"):\n            volumes_to_check.append("root")\n        for volume_name in volumes_to_check:\n            try:\n                if volume_name in self.vm.volumes:\n                    size = self.vm.volumes[volume_name].size\n                    usage = self.vm.volumes[volume_name].usage\n                    if size > 0 and usage / size > WARN_LEVEL:\n                        self.problem_volumes[volume_name] = usage / size\n            except exc.QubesDaemonAccessError:\n                continue\n\n\nclass VMUsageData:\n    def __init__(self, qubes_app):\n        self.qubes_app = qubes_app\n        self.problematic_vms = []\n\n        self.__populate_vms()\n\n    def __populate_vms(self):\n        for vm in self.qubes_app.domains:\n            try:\n                if vm.is_running():\n                    usage_data = VMUsage(vm)\n                    if usage_data.problem_volumes:\n                        self.problematic_vms.append(usage_data)\n            except (exc.QubesPropertyAccessError, exc.QubesVMNotFoundError):\n                continue\n\n    def get_vms_widgets(self):\n        for vm_usage in self.problematic_vms:\n            yield self.__create_widgets(vm_usage)\n\n    @staticmethod\n    def __create_widgets(vm_usage):\n        vm = vm_usage.vm\n\n        # icon widget\n        try:\n            icon = getattr(vm, "icon", vm.label.icon)\n        except exc.QubesPropertyAccessError:\n            icon = "appvm-black"\n        icon_vm = Gtk.IconTheme.get_default().load_icon(\n            icon, 16, Gtk.IconLookupFlags.FORCE_SIZE\n        )\n        icon_img = Gtk.Image.new_from_pixbuf(icon_vm)\n\n        # description widget\n        label_widget = Gtk.Label(xalign=0)\n\n        label_contents = []\n\n        for volume_name, usage in vm_usage.problem_volumes.items():\n            # pylint: disable=consider-using-f-string\n            label_contents.append(\n                _("volume <b>{}</b> is {:.1%} full").format(volume_name, usage)\n            )\n\n        label_text = f"<b>{vm.name}</b>: " + ", ".join(label_contents)\n        label_widget.set_markup(label_text)\n\n        return vm, icon_img, label_widget\n\n\nclass SettingsItem(Gtk.MenuItem):\n    def __init__(self, vm):\n        super().__init__()\n        self.vm = vm\n\n        self.set_label(_("Open Qube Settings"))\n\n        self.connect("activate", launch_preferences_dialog, self.vm.name)\n\n\ndef launch_preferences_dialog(_, vm):\n    vm = str(vm).strip("\'")\n    # pylint: disable=consider-using-with\n    subprocess.Popen(["qubes-vm-settings", vm])\n\n\nclass NeverNotifyItem(Gtk.CheckMenuItem):\n    def __init__(self, vm):\n        super().__init__()\n        self.vm = vm\n\n        self.set_label(_("Do not show notifications about this qube"))\n\n        try:\n            self.set_active(self.vm.features.get("disk-space-not-notify", False))\n        except exc.QubesDaemonCommunicationError:\n            self.set_active(False)\n            self.set_sensitive(False)\n\n        self.connect("toggled", self.toggle_state)\n\n    def toggle_state(self, _item):\n        try:\n            if self.get_active():\n                self.vm.features["disk-space-not-notify"] = 1\n            else:\n                del self.vm.features["disk-space-not-notify"]\n        except exc.QubesDaemonAccessError:\n            self.set_sensitive(False)\n\n\nclass VMMenu(Gtk.Menu):\n    def __init__(self, vm):\n        super().__init__()\n        self.vm = vm\n\n        self.add(NeverNotifyItem(self.vm))\n        self.add(SettingsItem(self.vm))\n\n        self.show_all()\n\n\nclass PoolWrapper:\n    """Wrapper for pools, to manage various exceptions thrown by properties."""\n\n    def __init__(self, pool: Pool):\n        self.pool = pool\n        self.has_error = False\n        # Pool.size and Pool.usage would each ask qubesd for the usage\n        # details again, take them from the same reply instead\n        self.usage_details = self._get_attribute("usage_details", {})\n        self.size = self.usage_details.get("data_size", None)\n        self.usage = self.usage_details.get("data_usage", None)\n        self.config = self._get_attribute("config", {})\n        self.name = self._get_attribute("name", "ERROR: pool name unknown")\n\n        self.metadata_size = self.usage_details.get("metadata_size", None)\n        self.metadata_usage = self.usage_details.get("metadata_usage", None)\n\n        if self.size and self.usage:\n            self.usage_perc = self.usage / self.size\n        else:\n            self.usage_perc = 0\n\n        if self.metadata_size and self.metadata_usage:\n            self.metadata_perc = self.metadata_usage / self.metadata_size\n        else:\n            self.metadata_perc = 0\n\n    def _get_attribute(self, attribute_name, default):\n        try:\n            return getattr(self.pool, attribute_name, default)\n        except exc.StoragePoolException:\n            self.has_error = True\n            return default\n\n\nclass PoolUsageData:\n    def __init__(self, qubes_app):\n        self.qubes_app = qubes_app\n\n        self.pools: List[PoolWrapper] = []\n        self.total_size = 0\n        self.used_size = 0\n        self.warning_message = []\n\n        self.__populate_pools()\n\n    def __populate_pools(self):\n        try:\n            pools = sorted(self.qubes_app.pools.values())\n        except exc.QubesDaemonAccessError:\n            pools = []\n        for pool in pools:\n            wrapped_pool = PoolWrapper(pool)\n            self.pools.append(wrapped_pool)\n\n            if wrapped_pool.has_error:\n                continue\n\n            if (\n                not wrapped_pool.size\n                or not wrapped_pool.usage\n                or "included_in" in wrapped_pool.config\n            ):\n                continue\n            self.total_size += wrapped_pool.size\n            self.used_size += wrapped_pool.usage\n\n            if wrapped_pool.usage_perc >= URGENT_WARN_LEVEL:\n                self.warning_message.append(\n                    _("\\n{:.1%} space left in pool {}").format(\n                        1 - wrapped_pool.usage_perc, wrapped_pool.name\n                    )\n                )\n\n            if wrapped_pool.metadata_perc >= URGENT_WARN_LEVEL:\n                # pylint: disable=consider-using-f-string\n                self.warning_message.append(\n                    _(\n                        "\\nMetadata space for pool {} is running out. "\n                        "Current usage: {:.0%}"\n                    ).format(wrapped_pool.name, wrapped_pool.metadata_perc)\n                )\n\n    def get_pools_widgets(self):\n        for p in self.pools:\n            yield self.__create_box(p)\n\n    def get_warning(self):\n        return self.warning_message\n\n    def get_usage(self):\n        if self.total_size > 0:\n            return self.used_size / self.total_size\n        return 0\n\n    @staticmethod\n    def __create_box(pool: PoolWrapper):\n        name_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)\n        percentage_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)\n        usage_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)\n\n        pool_name = Gtk.Label(xalign=0)\n\n        if pool.has_error:\n            # Pool with errors\n            formatted_name = f"<span color=\'red\'><b>{pool.name}</b></span>"\n        elif pool.size and "included_in" not in pool.config:\n            # normal pool\n            formatted_name = f"<b>{pool.name}</b>"\n        else:\n            # pool without data or included in another pool\n            formatted_name = f"<span color=\'grey\'><i>{pool.name}</i></span>"\n\n        pool_name.set_markup(formatted_name)\n        pool_name.set_margin_left(20)\n\n        name_box.pack_start(pool_name, True, True, 0)\n\n        if not pool.size or "included_in" in pool.config:\n            return name_box, percentage_box, usage_box\n\n        if pool.has_error:\n            error_desc = Gtk.Label(xalign=0)\n            error_desc.set_markup("Error accessing pool data")\n            error_desc.set_margin_left(40)\n            name_box.pack_start(error_desc, True, True, 0)\n            return name_box, percentage_box, usage_box\n\n        data_name = Gtk.Label(xalign=0)\n        data_name.set_markup("data")\n        data_name.set_margin_left(40)\n\n        name_box.pack_start(data_name, True, True, 0)\n\n        if pool.metadata_perc:\n            metadata_name = Gtk.Label(xalign=0)\n            metadata_name.set_markup("metadata")\n            metadata_name.set_margin_left(40)\n\n            name_box.pack_start(metadata_name, True, True, 0)\n\n        percentage_use = Gtk.Label()\n        percentage_use.set_markup(colored_percentage(pool.usage_perc))\n        percentage_use.set_justify(Gtk.Justification.RIGHT)\n\n        # empty label to guarantee proper alignment\n        percentage_box.pack_start(Gtk.Label(), True, True, 0)\n        percentage_box.pack_start(percentage_use, True, True, 0)\n\n        if pool.metadata_perc:\n            metadata_label = Gtk.Label()\n            metadata_label.set_markup(colored_percentage(pool.metadata_perc))\n            percentage_box.pack_start(metadata_label, True, True, 0)\n\n        numeric_label = Gtk.Label()\n        numeric_label.set_markup(\n            "<span color=\'grey\'><i>"\n            f"{size_to_human(pool.usage or 0)}/"\n            f"{size_to_human(pool.size or 0)}</i></span>"\n        )\n        numeric_label.set_justify(Gtk.Justification.RIGHT)\n\n        # pack with empty labels to guarantee proper alignment\n        usage_box.pack_start(Gtk.Label(), True, True, 0)\n        usage_box.pack_start(numeric_label, True, True, 0)\n        usage_box.pack_start(Gtk.Label(), True, True, 0)\n\n        return name_box, percentage_box, usage_box\n\n\ndef colored_percentage(value):\n    if value < WARN_LEVEL:\n        color = "green"\n    elif value < URGENT_WARN_LEVEL:\n        color = "orange"\n    else:\n        color = "red"\n\n    # pylint: disable=consider-using-f-string\n    result = "<span color=\'{}\'>{:.1%}</span>".format(color, value)\n\n    return result\n\n\ndef emit_notification(gtk_app, title, text, vm=None):\n    notification = Gio.Notification.new(title)\n    notification.set_priority(Gio.NotificationPriority.HIGH)\n    notification.set_body(text)\n    notification.set_icon(Gio.ThemedIcon.new("dialog-warning"))\n\n    if vm:\n        notification.add_button(_("Open qube settings"), f"app.prefs::{vm.name}")\n\n    gtk_app.send_notification(None, notification)\n\n\nclass DiskSpace(Gtk.Application):\n    def __init__(self, qubes_app, dispatcher, **properties):\n        super().__init__(**properties)\n\n        self.fullscreen_window_hack = get_fullscreen_window_hack()\n        self.pool_warned = False\n        self.vms_warned = set()\n\n        self.qubes_app = qubes_app\n        self.dispatcher = dispatcher\n\n        self.set_application_id("org.qubes.qui.tray.DiskSpace")\n        self.register()\n\n        # for some reaslon pylint doesn\'t see GLib.VariantType.new\n        # pylint: disable=no-member\n        prefs_action = Gio.SimpleAction.new("prefs", GLib.VariantType.new("s"))\n        prefs_action.connect("activate", launch_preferences_dialog)\n        self.add_action(prefs_action)\n\n        self.icon = Gtk.StatusIcon()\n        self.icon.connect("button-press-event", self.make_menu)\n        self.refresh_icon()\n\n        GObject.timeout_add_seconds(120, self.refresh_icon)\n\n    def refresh_icon(self):\n        try:\n            self.check_disk_usage()\n        except Exception:  # pylint: disable=broad-except\n            # an exception would make GLib remove the timer for good; log it\n            # and try again on the next tick, e.g. after qubesd restarted\n            logger.exception("Failed to check disk usage")\n        return True  # needed for Gtk to correctly loop the function\n\n    def check_disk_usage(self):\n        pool_data = PoolUsageData(self.qubes_app)\n        vm_data = VMUsageData(self.qubes_app)\n        pool_warning = pool_data.get_warning()\n        vm_warning = vm_data.problematic_vms\n\n        # set icon\n        self.set_icon_state(pool_warning=pool_warning, vm_warning=vm_warning)\n\n        # emit notification\n        if pool_warning:\n            if not self.pool_warned:\n                emit_notification(\n                    self,\n                    _("Disk usage warning!"),\n                    _("You are running out of disk space.") + "".join(pool_warning),\n                )\n                self.pool_warned = True\n        else:\n            self.pool_warned = False\n\n        if vm_warning:\n            currently_problematic_vms = [x.vm for x in vm_warning]\n\n            self.vms_warned = {\n                vm for vm in self.vms_warned if vm in currently_problematic_vms\n            }\n            for vm in currently_problematic_vms:\n                if (\n                    not vm.features.get("disk-space-not-notify", False)\n                    and vm not in self.vms_warned\n                ):\n                    emit_notification(\n                        self,\n                        _("Qube usage warning"),\n                        _("Qube {} is running out of storage space.").format(vm.name),\n                        vm=vm,\n                    )\n                    self.vms_warned.add(vm)\n        else:\n            self.vms_warned = set()\n\n    def set_icon_state(self, pool_warning=None, vm_warning=None):\n        if pool_warning or vm_warning:\n            self.icon.set_from_icon_name("qui-disk-space-warn")\n            text = _("<b>Qubes Disk Space Monitor</b>\\n\\nWARNING!")\n            if pool_warning:\n                text += _("\\nYou are running out of disk space.\\n") + "".join(\n                    pool_warning\n                )\n            if vm_warning:\n                text += _(\n                    "\\nThe following qubes are running out of space: "\n                ) + ", ".join([x.vm.name for x in vm_warning])\n            self.icon.set_tooltip_markup(text)\n        else:\n            self.icon.set_from_icon_name("qui-disk-space")\n            self.icon.set_tooltip_markup(\n                _("<b>Qubes Disk Space Monitor</b>\\nView free disk space.")\n            )\n\n    def make_menu(self, _unused, _event):\n        pool_data = PoolUsageData(self.qubes_app)\n        vm_data = VMUsageData(self.qubes_app)\n\n        menu = Gtk.Menu()\n        self.fullscreen_window_hack.show_for_widget(menu)\n\n        menu.append(self.make_top_box(pool_data))\n\n        menu.append(self.make_title_item("Volumes"))\n\n        grid = Gtk.Grid()\n        col_no = 0\n        for label1, label2, label3 in pool_data.get_pools_widgets():\n            grid.attach(label1, 0, col_no, 1, 1)\n            grid.attach(label2, 1, col_no, 1, 1)\n            grid.attach(label3, 2, col_no, 1, 1)\n            col_no += 1\n\n        grid.set_column_spacing(20)\n        grid_menu_item = Gtk.MenuItem()\n        grid_menu_item.add(grid)\n        grid_menu_item.set_sensitive(False)\n        menu.append(grid_menu_item)\n\n        if vm_data.problematic_vms:\n            menu.append(self.make_title_item(_("Qubes warnings")))\n\n            for vm, label1, label2 in vm_data.get_vms_widgets():\n                hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)\n                hbox.pack_start(label1, False, False, 0)\n                hbox.pack_start(label2, False, False, 5)\n\n                vm_menu_item = Gtk.MenuItem()\n                vm_menu_item.add(hbox)\n\n                vm_menu_item.set_submenu(VMMenu(vm))\n\n                menu.append(vm_menu_item)\n\n        menu.set_reserve_toggle_size(False)\n\n        menu.show_all()\n        menu.popup_at_pointer(None)  # use current event\n\n    @staticmethod\n    def make_title_item(text):\n        label = Gtk.Label(xalign=0)\n        label.set_markup(_("<b>{}</b>").format(text))\n        menu_item = Gtk.MenuItem()\n        menu_item.add(label)\n        menu_item.set_sensitive(False)\n        return menu_item\n\n    @staticmethod\n    def make_top_box(pool_data):\n        grid = Gtk.Grid()\n\n        name_label = Gtk.Label(xalign=0)\n        name_label.set_markup(_("<b>Total disk usage</b>"))\n\n        percentage_value = Gtk.Label()\n        percentage_value.set_markup(colored_percentage(pool_data.get_usage()))\n        percentage_value.set_margin_top(10)\n\n        progress_bar = Gtk.LevelBar()\n        progress_bar.set_min_value(0)\n        progress_bar.set_max_value(100)\n        progress_bar.set_value(pool_data.get_usage() * 100)\n        progress_bar.set_vexpand(True)\n        progress_bar.set_hexpand(True)\n        progress_bar.set_margin_left(20)\n        progress_bar.set_margin_right(10)\n        progress_bar.set_margin_top(10)\n\n        grid.attach(name_label, 0, 0, 1, 1)\n        grid.attach(progress_bar, 0, 1, 1, 1)\n        grid.attach(percentage_value, 1, 1, 1, 1)\n\n        progress_bar_item = Gtk.MenuItem()\n        progress_bar_item.add(grid)\n\n        progress_bar_item.set_sensitive(False)\n\n        return progress_bar_item\n\n\ndef main():\n    qubes_app = Qubes()\n    # Events keep the list of qubes and their power state up to date, so\n    # qubes created after the widget started are checked too.\n    dispatcher = qubesadmin.events.EventsDispatcher(qubes_app)\n    app = DiskSpace(qubes_app, dispatcher)\n\n    loop = asyncio.get_event_loop()\n    return_code = qui.utils.run_asyncio_and_show_errors(\n        loop,\n        [asyncio.ensure_future(dispatcher.listen_for_events())],\n        "Qubes Disk Space Monitor",\n    )\n    del app\n    return return_code\n\n\nif __name__ == "__main__":\n    sys.exit(main())\n'

CALLS = collections.Counter()
_orig_call = qubesadmin.app.QubesLocal.qubesd_call


def counted(self, dest, method, arg=None, payload=None, payload_stream=None):
    CALLS[method] += 1
    return _orig_call(self, dest, method, arg, payload, payload_stream)


qubesadmin.app.QubesLocal.qubesd_call = counted


def take():
    result = dict(sorted(CALLS.items()))
    CALLS.clear()
    return result


def total(calls):
    return sum(calls.values())


class FakeStatusIcon:
    def __init__(self, *_a, **_k):
        self.tooltip = None
        self.icon_name = None

    def connect(self, *_a, **_k):
        return 0

    def set_from_icon_name(self, name):
        self.icon_name = name

    def set_tooltip_markup(self, text):
        self.tooltip = text

    def set_visible(self, *_a):
        pass


Gtk.StatusIcon = FakeStatusIcon
Gtk.main = lambda: None  # installed disk_space runs Gtk.main() in __init__
TIMERS = []
GObject.timeout_add_seconds = lambda _s, cb, *a: TIMERS.append(cb) or 0
GLib.timeout_add_seconds = lambda _s, cb, *a: TIMERS.append(cb) or 0


def stub_app(cls):
    cls.register = lambda self, *a: True
    cls.send_notification = lambda self, *a: None
    cls.withdraw_notification = lambda self, *a: None


def out(*args):
    print(*args)
    sys.stdout.flush()


print("python3-qubesadmin:", qubesadmin.__file__)

# ---------------------------------------------------------------- 1. disk space
import qui.tray.disk_space as ds_inst  # noqa: E402

ds_patched = types.ModuleType("qui.tray.disk_space_patched")
ds_patched.__package__ = "qui.tray"
ds_patched.__file__ = "<patched disk_space.py>"
exec(compile(PATCHED_DISK_SPACE, "<patched disk_space.py>", "exec"), ds_patched.__dict__)
for mod in (ds_inst, ds_patched):
    stub_app(mod.DiskSpace)

TIMERS.clear()
CALLS.clear()
t0 = time.monotonic()
app_a = ds_inst.DiskSpace()
out(f"1a installed: first refresh {total(take())} calls ({time.monotonic() - t0:.2f} s)")
tick_a = TIMERS[0]
for i in range(2):
    t0 = time.monotonic()
    tick_a()
    calls = take()
    out(f"1a installed: tick {i + 1}: {total(calls)} calls ({time.monotonic() - t0:.2f} s) {calls}")

TIMERS.clear()
qapp_b = qubesadmin.Qubes()
disp_b = qubesadmin.events.EventsDispatcher(qapp_b)
t0 = time.monotonic()
app_b = ds_patched.DiskSpace(qapp_b, disp_b)
out(f"1b patched: first refresh {total(take())} calls ({time.monotonic() - t0:.2f} s)")
tick_b = TIMERS[0]
loop = asyncio.get_event_loop()
listener = asyncio.ensure_future(disp_b.listen_for_events())
loop.run_until_complete(asyncio.sleep(3))
out(f"1b patched: events connection up (connection-established handled), calls by handlers: {total(take())}")
for i in range(3):
    t0 = time.monotonic()
    tick_b()
    calls = take()
    out(f"1b patched: tick {i + 1}: {total(calls)} calls ({time.monotonic() - t0:.2f} s) {calls}")
    loop.run_until_complete(asyncio.sleep(0.5))


def summary(mod, qapp):
    pools = mod.PoolUsageData(qapp)
    vms = mod.VMUsageData(qapp)
    return {
        "pools": sorted((p.name, p.has_error, p.size, bool(p.usage)) for p in pools.pools),
        "pool warnings": sorted(w.split(" pool ")[-1] for w in pools.get_warning()),
        "total size": pools.total_size,
        "qubes over the level": sorted(
            (u.vm.name, sorted(u.problem_volumes)) for u in vms.problematic_vms),
    }


for mod in (ds_inst, ds_patched):
    mod.WARN_LEVEL = mod.URGENT_WARN_LEVEL = 0.02
sum_a = summary(ds_inst, app_a.qubes_app)
sum_b = summary(ds_patched, qapp_b)
take()
out("1c results with warning levels at 2 %:", "IDENTICAL" if sum_a == sum_b else "DIFFERENT")
for key in sum_a:
    out(f"   {key}: installed={sum_a[key]}" + ("" if sum_a[key] == sum_b[key] else f" patched={sum_b[key]}"))
listener.cancel()
try:
    loop.run_until_complete(listener)
except BaseException:  # noqa: B036  cancelled
    pass

# ---------------------------------------------------------------- 2. B2
VMC = qubesadmin.app.VMCollection
orig_refresh = VMC.refresh_cache


def fill_only_empty(self, force=False):
    listed = force or self._vm_list is None
    orig_refresh(self, force)
    if listed and self.app.cache_enabled:
        for vm in self._vm_objects.values():
            if vm._power_state_cache is None:
                vm._power_state_cache = self._vm_list[vm.name].get("state")


def b2_run():
    app = qubesadmin.Qubes()
    qubesadmin.events.EventsDispatcher(app)
    list(app.domains)
    app._invalidate_cache_all()  # what connection-established does
    take()
    t0 = time.monotonic()
    states = {vm.name: vm.get_power_state() for vm in app.domains}
    elapsed = time.monotonic() - t0
    calls = take()
    bad = [n for n, st in states.items()
           if app.domains[n]._get_current_state()["power_state"] != st]
    take()
    return calls, elapsed, len(states), bad


a = b2_run()
VMC.refresh_cache = fill_only_empty
b = b2_run()
VMC.refresh_cache = orig_refresh
out("2a installed 4.3.36: calls=%s time=%.3fs qubes=%d mismatches=%s" % a)
out("2b fill-only-empty: calls=%s time=%.3fs qubes=%d mismatches=%s" % b)

# ---------------------------------------------------------------- 3. B1
import qui  # noqa: E402
import qui.decorators as dec_inst  # noqa: E402
import qui.tray.domains as dom  # noqa: E402

src = open(dec_inst.__file__).read()
hunks = [
    (
        "            if self.vm:\n"
        "                self.label.set_label(self.vm.name)\n"
        "            else:\n",
        "            if self.vm:\n"
        "                self.label.set_label(self.vm.name)\n"
        '                if self.vm.klass != "AdminVM":\n'
        "                    # disk usage is read only when the tooltip is shown\n"
        "                    self.label.set_has_tooltip(True)\n"
        '                    self.label.connect("query-tooltip", self.on_query_tooltip)\n'
        "            else:\n",
    ),
    (
        "                if not self.cur_storage or storage_changed:\n",
        "                if storage_changed:\n",
    ),
    (
        "                if not self.max_storage or storage_changed:\n"
        "                    try:\n"
        '                        self.max_storage = self.vm.volumes["private"].size / 1024**3\n'
        "                    except (exc.QubesDaemonNoResponseError, KeyError):\n"
        "                        self.max_storage = 0\n",
        "                    try:\n"
        '                        self.max_storage = self.vm.volumes["private"].size / 1024**3\n'
        "                    except (exc.QubesDaemonNoResponseError, KeyError):\n"
        "                        self.max_storage = 0\n"
        "                elif self.cur_storage is None:\n"
        "                    # not read yet, on_query_tooltip() will do it\n"
        "                    return\n",
    ),
    (
        "            self.label.set_tooltip_markup(tooltip)\n",
        "            self.label.set_tooltip_markup(tooltip)\n"
        "\n"
        "        def on_query_tooltip(self, *_args):\n"
        "            if self.cur_storage is None:\n"
        "                self.update_tooltip(storage_changed=True)\n"
        "            # let Gtk show the tooltip markup set by update_tooltip()\n"
        "            return False\n",
    ),
]
for old, new in hunks:
    assert src.count(old) == 1, old
    src = src.replace(old, new)
dec_patched = types.ModuleType("qui.decorators")
dec_patched.__file__ = dec_inst.__file__ + " (patched)"
exec(compile(src, dec_patched.__file__, "exec"), dec_patched.__dict__)
stub_app(dom.DomainTray)


def run_domains(dec_module, label):
    qui.decorators = dec_module
    sys.modules["qui.decorators"] = dec_module
    qapp = qubesadmin.Qubes()
    disp = qubesadmin.events.EventsDispatcher(qapp)
    stats = qubesadmin.events.EventsDispatcher(qapp, api_method="admin.vm.Stats")
    take()
    t0 = time.monotonic()
    tray = dom.DomainTray("org.qubes.qui.tray.Domains.perfcheck", qapp, disp, stats)
    tray.initialize_menu()
    elapsed = time.monotonic() - t0
    startup = take()
    halted = {}
    for vm, item in tray.menu_items.items():
        if item.vm is None or vm.klass == "AdminVM" or vm.is_running():
            continue
        halted[str(vm)] = item
    take()
    tips = {}
    for name, item in sorted(halted.items()):
        item.name.label.emit("query-tooltip", 0, 0, False, Gtk.Tooltip())
        tips[name] = item.name.label.get_tooltip_markup()
    hover = take()
    storage = {k: v for k, v in startup.items() if k.startswith("admin.vm.volume.")}
    out(f"3 {label}: startup {total(startup)} calls in {elapsed:.2f} s, storage calls "
        f"{total(storage)} {storage}; {len(halted)} halted rows; querying their "
        f"tooltips: {total(hover)} calls")
    tray._disconnect_signals(None)
    tray.tray_menu.destroy()
    return tips


tips_a = run_domains(dec_inst, "installed")
tips_b = run_domains(dec_patched, "patched")
qui.decorators = dec_inst
sys.modules["qui.decorators"] = dec_inst
same = [n for n in tips_a if tips_a[n] == tips_b.get(n)]
out(f"3 halted-row tooltips identical: {len(same)}/{len(tips_a)}")
for n in tips_a:
    if tips_a[n] != tips_b.get(n):
        out("   DIFF", n, repr(tips_a[n]), repr(tips_b.get(n)))
if tips_a:
    n = sorted(tips_a)[0]
    out("   example", n, repr(tips_b[n]))
