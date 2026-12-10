#!/usr/bin/env bash
# (h) Can this host do S3? Read-only. Never suspends.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
LABEL=${LABEL:-}
begin_test s3check

state=$(cat "$SYS/power/state" 2> /dev/null || echo "")
mem_sleep=$(cat "$SYS/power/mem_sleep" 2> /dev/null || echo "")
acpi_line=$(dmesg | grep -m1 -o 'ACPI: PM: (supports[^)]*)' || dmesg | grep -m1 -o 'ACPI: (supports[^)]*)' || echo "not in dmesg")
dsdt_s3=0
for t in "$SYS"/firmware/acpi/tables/DSDT "$SYS"/firmware/acpi/tables/SSDT*; do
	[ -r "$t" ] && dsdt_s3=$((dsdt_s3 + $(grep -a -c '_S3_' "$t" || true)))
done
xen_sleep=$(xl dmesg 2> /dev/null | grep -i -E 'ACPI sleep modes|S3' | head -3 | tr '\n' ' ' || true)
vendor=$(cat "$SYS/class/dmi/id/sys_vendor" 2> /dev/null || echo "?")
product=$(cat "$SYS/class/dmi/id/product_name" 2> /dev/null || echo "?")
ipmi=$(ls /dev/ipmi* "$SYS"/class/ipmi 2> /dev/null | head -1 || true)

fw=no
[ "$dsdt_s3" -gt 0 ] && fw=yes
kern=no
[[ " $state " == *" mem "* ]] && [[ $mem_sleep == *deep* ]] && kern=yes
{
	echo "machine: $vendor $product"
	echo "/sys/power/state: $state"
	echo "/sys/power/mem_sleep: ${mem_sleep:-absent}"
	echo "kernel ACPI line: $acpi_line"
	echo "_S3_ objects in DSDT/SSDT: $dsdt_s3"
	echo "Xen boot messages: ${xen_sleep:-none}"
	echo "out-of-band console (IPMI device in dom0): ${ipmi:-none seen}"
	echo
	echo "Firmware offers S3: $fw. dom0 kernel offers S3 (mem with deep): $kern."
	if [ "$fw" = yes ] && [ "$kern" = yes ]; then
		echo "Real S3 was NOT run: this script never suspends. On a rented server a failed resume needs a power cycle from the provider panel."
		echo "Run it only with an out-of-band console, by hand: see TEST-PLAN.md, condition 2."
	else
		echo "Real S3 is NOT possible on this host: the firmware or the dom0 kernel does not offer S3. Condition 2 (real suspend/resume) cannot be tested here."
	fi
} | tee "$OUT/s3.txt"
result "firmware_s3=$fw kernel_s3=$kern real_s3_run=no"
