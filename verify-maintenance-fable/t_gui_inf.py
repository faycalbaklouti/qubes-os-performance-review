"""Run the REAL ProgressPage.handle_err_line/_sanitize_line source text from
qubes-desktop-linux-manager (extracted with ast, GLib stubbed) on progress
lines that qubes-vm-update --just-print-progress can print."""
import ast, re, sys, textwrap, types
src = open(sys.argv[1]).read()
tree = ast.parse(src)
funcs = {}
for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef) and node.name == "ProgressPage":
        for f in node.body:
            if isinstance(f, ast.FunctionDef) and f.name in ("handle_err_line", "_sanitize_line"):
                funcs[f.name] = textwrap.dedent(ast.get_source_segment(src, f))
ns = {"re": re, "GLib": types.SimpleNamespace(idle_add=lambda *a, **k: None),
      "UpdateStatus": types.SimpleNamespace(from_name=lambda n: n)}
exec("class P:\n" + textwrap.indent("@staticmethod\n" + funcs["_sanitize_line"], "    ")
     + "\n" + textwrap.indent(funcs["handle_err_line"], "    "), ns)
class Row:
    def set_update_progress(self, p): pass
    def get_update_progress(self): return 0
    def set_status(self, s): pass
p = ns["P"](); p.set_total_progress = lambda x: None
rows = {"evil": Row(), "good": Row()}
for line in (b"evil updating 12.5\n", b"evil updating nan\n", b"evil updating inf\n", b"evil updating -inf\n"):
    try:
        p.handle_err_line(line, rows); print(line, "-> handled")
    except Exception as e:
        print(line, "-> UNCAUGHT", type(e).__name__, e)
