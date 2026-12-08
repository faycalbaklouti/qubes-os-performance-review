verify-netvm-fable: files of the adversarial verifier for notes/netvm.md (2026-12-08)
vnf.sh, vnf-tcp.py   netns functional tests of the upstream Qubes nft rules + flowtable (AWS host, Linux 7.0, NOT Xen/Qubes)
vnf-run1.txt         output of vnf.sh (T1, T6, T5, T5b, T3, T4). Its two "TD" blocks are VOID (forged packets had the wrong
                     source address in that run); use vnf-run2-td.txt instead.
vnf-td.sh, vnf-run2-td.txt   forged-sequence-number test (TD), corrected
vnf-t7.sh, vnf-run3-t7.txt   anti-spoofing test with a second vif (T7)
fwdbench-rerun.txt   re-run of the reviewer's tmp-netvm/fwdbench.sh (CPUs 14/15 were NOT idle during the re-run)
sample60.py, fol.py, jtest.py, foliotest.py   read-only measurement scripts
EVIDENCE-journald-whonix.txt  raw observations (lab sys-whonix, lab dom0, and the real-hardware disposable)
