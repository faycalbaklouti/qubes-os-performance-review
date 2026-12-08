#!/bin/bash
# Lab only (dom0): create the two throwaway qubes for the qrexec-io area.
set -e
for n in 1 2; do
  vm=pb-qrx-$n
  if ! qvm-check -q "$vm" 2>/dev/null; then
    qvm-create --class AppVM --template fedora-44-xfce --label gray "$vm"
  fi
  qvm-prefs "$vm" memory 400
  qvm-prefs "$vm" maxmem 1500
done
qvm-start --skip-if-running pb-qrx-1 pb-qrx-2
qvm-ls --raw-data --fields NAME,STATE,MEMORY,MAXMEM,NETVM pb-qrx-1 pb-qrx-2 2>/dev/null || qvm-ls --raw-data --fields NAME,STATE,MEMORY,NETVM | grep pb-qrx
