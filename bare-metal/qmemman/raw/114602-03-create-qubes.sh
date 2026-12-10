
set -u
T=fedora-44-xfce
QS="c1 c2 c3 i1 i2 i3 i4 i5 i6 i7"
for n in $QS; do
  q=perf2bm-qm-$n
  qvm-create --class AppVM --template $T --label red $q || { echo "create $q failed"; exit 1; }
  qvm-prefs $q memory 400; qvm-prefs $q maxmem 4000; qvm-prefs $q vcpus 2; qvm-prefs $q netvm ''
  qvm-features $q perf2bm-throwaway 1
done
for n in $QS; do q=perf2bm-qm-$n; echo "$q $(qvm-prefs $q memory) $(qvm-prefs $q maxmem) $(qvm-prefs $q vcpus) $(qvm-prefs $q virt_mode) netvm=$(qvm-prefs $q netvm) kernel=$(qvm-prefs $q kernel)"; done
t0=$(date +%s.%N)
qvm-start $(for n in $QS; do echo perf2bm-qm-$n; done); echo "qvm-start rc=$? secs=$(echo "$(date +%s.%N) - $t0" | bc)"
qvm-ls --running
xl list
xl info | grep free_memory
