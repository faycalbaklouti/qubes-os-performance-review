# ftrace helpers (function tracer limited to the named functions)
T=/sys/kernel/tracing
tr_off() { echo 0 > $T/tracing_on; echo nop > $T/current_tracer; : > $T/set_ftrace_filter; : > $T/trace; }
tr_start() {
    echo 0 > $T/tracing_on; echo nop > $T/current_tracer; : > $T/set_ftrace_filter
    local f n=0
    for f in "$@"; do if echo "$f" >> $T/set_ftrace_filter 2>/dev/null; then n=$((n+1)); else echo "tr: cannot trace $f"; fi; done
    if [ $n -eq 0 ] || grep -q 'all functions enabled' $T/set_ftrace_filter; then echo "tr: no filter, tracing NOT started"; return 1; fi
    echo function > $T/current_tracer; : > $T/trace; echo 1 > $T/tracing_on
}
tr_stop() { echo 0 > $T/tracing_on; }
