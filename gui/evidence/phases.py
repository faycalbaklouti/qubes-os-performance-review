# shared phase schedule (seconds from T0): name, start, dur, fps, nrect, rw, rh
PH = [
 ('idle',      0, 20,   0,   0,   0,   0),
 ('1rect@10',  25, 20,  10,   1, 100,  20),
 ('50rect@10', 50, 20,  10,  50,   8,  16),
 ('200rect@10',75, 20,  10, 200,   8,  16),
 ('full@30',  100, 20,  30,   1, 800, 600),
 ('1rect@100',125, 20, 100,   1,  40,  16),
 ('latency',  150, 24,   0,   0,   0,   0),
]
END = 180
