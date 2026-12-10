| | s1w1-stock | s1w2-patched | s1w3-stock | s2w1-stock | s2w2-patched | s2w3-stock |
|---|---|---|---|---|---|---|
| window (UTC) | 11:49:21-11:53:21 | 11:53:52-11:57:53 | 11:58:23-12:02:23 | 12:03:14-12:07:14 | 12:07:46-12:11:46 | 12:12:17-12:16:17 |
| window length | 240.07 s | 240.06 s | 240.07 s | 240.07 s | 240.07 s | 240.08 s |
| meminfo reports (input), churn qubes c1/c2/c3 | 2510 (257/264/262) | 857 (252/256/261) | 2526 (257/248/263) | 2539 (262/257/256) | 843 (252/248/260) | 2533 (262/260/256) |
| **applied balances** | **1283** | **49** | **1209** | **1203** | **49** | **1213** |
| gap between balances min / median / max | 0.007 / 0.120 / 0.823 s | 0.321 / 5.004 / 5.005 s | 0.004 / 0.120 / 1.032 s | 0.006 / 0.121 / 0.922 s | 0.329 / 5.004 / 5.005 s | 0.007 / 0.119 / 1.033 s |
| gap p10 / p90 | 0.107 / 0.320 s | 5.004 / 5.005 s | 0.108 / 0.412 s | 0.107 / 0.413 s | 5.004 / 5.005 s | 0.108 / 0.413 s |
| gaps under 1 s / under 4.9 s | 1282 / 1282 | 1 / 1 | 1207 / 1208 | 1202 / 1202 | 1 / 1 | 1211 / 1212 |
| **`memory/target` writes** (= daemon `mem-set` lines) | **14108** (= 14108) | **539** (= 539) | **13279** (= 13279) | **13225** (= 13225) | **539** (= 539) | **13335** (= 13335) |
| memory moved (sum of target changes) | 915,968 MiB | 105,352 MiB | 929,693 MiB | 927,482 MiB | 103,346 MiB | 952,352 MiB |
| balances that hit the donor-wait timeout | 1 of 1283 (0%) | 0 of 49 (0%) | 3 of 1209 (0%) | 0 of 1203 (0%) | 0 of 49 (0%) | 1 of 1213 (0%) |
| below-pref balances / daemon error lines | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| balances per meminfo report | 0.51 | 0.06 | 0.48 | 0.47 | 0.06 | 0.48 |
| target writes per meminfo report | 5.62 | 0.63 | 5.26 | 5.21 | 0.64 | 5.26 |
| qmemmand CPU, /proc / cgroup (not a claim) | 8.97 / 8.98 s | 2.85 / 2.85 s | 8.81 / 8.81 s | 8.94 / 8.94 s | 2.81 / 2.81 s | 8.65 / 8.65 s |
| Xen free memory min / median / max (1 s samples) | 215 / 489 / 1354 MiB | 264 / 264 / 1047 MiB | 202 / 457 / 1284 MiB | 202 / 434 / 1499 MiB | 264 / 264 / 923 MiB | 210 / 455 / 1292 MiB |
| xen-balloon CPU ticks, busiest qube | i4 7291 | c2 1539 | i5 7482 | i4 7746 | c2 1611 | i4 7800 |
| xen-balloon CPU ticks, all 10 qubes | 54957 | 6070 | 56077 | 55691 | 5931 | 56863 |
| guest pswpin / pswpout (all qubes) | 97 / 0 | 18 / 0 | 4 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| guest OOM kills | 0 | 0 | 0 | 0 | 0 | 0 |
| lowest MemAvailable in any qube | 1745 MiB | 2150 MiB | 1820 MiB | 1760 MiB | 2146 MiB | 1840 MiB |
| dom0 lowest MemAvailable / pswpin / pswpout | 2810 MiB / 0 / 0 | 2848 MiB / 0 / 0 | 2844 MiB / 0 / 0 | 2844 MiB / 0 / 0 | 2841 MiB / 0 / 0 | 2841 MiB / 0 / 0 |
| domain events in window / running set same | 0 / True | 0 / True | 0 / True | 0 / True | 0 / True | 0 / True |
| other journal lines in window (identifiers) | NetworkManager 60; qrexec-policy-daemon 10 | NetworkManager 60; systemd 33; kernel 3; audit 2; dbus-broker 1; systemd-logind 1 | NetworkManager 60; anacron 5; CROND 4; run-parts 2 | NetworkManager 72 | NetworkManager 72 | NetworkManager 72 |

| qube | s1w1-stock | s1w2-patched | s1w3-stock | s2w1-stock | s2w2-patched | s2w3-stock |
|---|---|---|---|---|---|---|
| c1 | 1745 MiB, 0/0, 7076 t | 2161 MiB, 2/0, 1336 t | 1820 MiB, 1/0, 6507 t | 1816 MiB, 0/0, 6460 t | 2191 MiB, 0/0, 1246 t | 1854 MiB, 0/0, 6939 t |
| c2 | 1804 MiB, 17/0, 6591 t | 2150 MiB, 3/0, 1539 t | 1859 MiB, 1/0, 6533 t | 1760 MiB, 0/0, 6357 t | 2146 MiB, 0/0, 1611 t | 1840 MiB, 0/0, 6522 t |
| c3 | 1791 MiB, 18/0, 6073 t | 2222 MiB, 1/0, 1246 t | 1830 MiB, 1/0, 6306 t | 1846 MiB, 0/0, 5900 t | 2227 MiB, 0/0, 1258 t | 1874 MiB, 0/0, 6444 t |
| i1 | 1784 MiB, 15/0, 3212 t | 2201 MiB, 3/0, 216 t | 1847 MiB, 1/0, 3276 t | 1814 MiB, 0/0, 3223 t | 2195 MiB, 0/0, 198 t | 1852 MiB, 0/0, 3374 t |
| i2 | 1851 MiB, 20/0, 3157 t | 2220 MiB, 2/0, 215 t | 1853 MiB, 0/0, 3236 t | 1791 MiB, 0/0, 3112 t | 2214 MiB, 0/0, 187 t | 1852 MiB, 0/0, 3289 t |
| i3 | 1803 MiB, 8/0, 3146 t | 2222 MiB, 3/0, 204 t | 1866 MiB, 0/0, 3219 t | 1809 MiB, 0/0, 3176 t | 2216 MiB, 0/0, 184 t | 1866 MiB, 0/0, 3320 t |
| i4 | 2139 MiB, 5/0, 7291 t | 2267 MiB, 3/0, 307 t | 1929 MiB, 0/0, 7364 t | 1917 MiB, 0/0, 7746 t | 2197 MiB, 0/0, 511 t | 1880 MiB, 0/0, 7800 t |
| i5 | 1906 MiB, 10/0, 6881 t | 2238 MiB, 1/0, 304 t | 1962 MiB, 0/0, 7482 t | 1942 MiB, 0/0, 7570 t | 2248 MiB, 0/0, 246 t | 1901 MiB, 0/0, 7536 t |
| i6 | 2031 MiB, 4/0, 5733 t | 2244 MiB, 0/0, 414 t | 1960 MiB, 0/0, 6760 t | 1958 MiB, 0/0, 6354 t | 2302 MiB, 0/0, 288 t | 1985 MiB, 0/0, 6040 t |
| i7 | 1918 MiB, 0/0, 5797 t | 2176 MiB, 0/0, 289 t | 1926 MiB, 0/0, 5394 t | 1895 MiB, 0/0, 5793 t | 2210 MiB, 0/0, 202 t | 1855 MiB, 0/0, 5599 t |

{
 "stock_balances": [
  1203,
  1283,
  [
   1283,
   1209,
   1203,
   1213
  ]
 ],
 "stock_target_writes_total": [
  13225,
  14108,
  [
   14108,
   13279,
   13225,
   13335
  ]
 ],
 "stock_target_moved_MiB_total": [
  915968,
  952352,
  [
   915968,
   929693,
   927482,
   952352
  ]
 ],
 "stock_meminfo_updates_total": [
  2510,
  2539,
  [
   2510,
   2526,
   2539,
   2533
  ]
 ],
 "stock_balances_with_donor_wait_timeout": [
  0,
  3,
  [
   1,
   3,
   0,
   1
  ]
 ],
 "stock_balloon_ticks_all": [
  54957,
  56863,
  [
   54957,
   56077,
   55691,
   56863
  ]
 ],
 "stock_balloon_ticks_busiest": [
  7291,
  7800,
  [
   7291,
   7482,
   7746,
   7800
  ]
 ],
 "stock_cpu_cgroup_s": [
  8.648,
  8.978,
  [
   8.978,
   8.809,
   8.936,
   8.648
  ]
 ],
 "patched_balances": [
  49,
  49,
  [
   49,
   49
  ]
 ],
 "patched_target_writes_total": [
  539,
  539,
  [
   539,
   539
  ]
 ],
 "patched_target_moved_MiB_total": [
  103346,
  105352,
  [
   105352,
   103346
  ]
 ],
 "patched_meminfo_updates_total": [
  843,
  857,
  [
   857,
   843
  ]
 ],
 "patched_balances_with_donor_wait_timeout": [
  0,
  0,
  [
   0,
   0
  ]
 ],
 "patched_balloon_ticks_all": [
  5931,
  6070,
  [
   6070,
   5931
  ]
 ],
 "patched_balloon_ticks_busiest": [
  1539,
  1611,
  [
   1539,
   1611
  ]
 ],
 "patched_cpu_cgroup_s": [
  2.805,
  2.851,
  [
   2.851,
   2.805
  ]
 ]
}
