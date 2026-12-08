verify-qmemman-fix-fable (adversarial verification of notes/qmemman-fix.md, 2026-12-08)
Trees:   pre/  = git archive 73933dd qubes + new tests file;  post/ = git archive be9ed46 qubes
         (recreate: git -C ../qmemman-fix/qubes-core-admin archive be9ed46 qubes | tar -x -C post)
adv/     real patched modules + FakeXen from the patch tests; run: QTREE=$PWD/../post python3 adv_X.py
         adv_a_timerfail (Timer.start failure), adv_b_flagpoll (force_refresh polling), adv_c_stress (real threads),
         adv_e_sigfuzz (old vs new significance), adv_f_avail (avail file after an applied balance)
sim/     copy of ../qmemman-fix/sim plus my drivers: myreplay.py, mystress*.py, feedback.py; variants/growth = my experiment
results/ outputs of all of the above
