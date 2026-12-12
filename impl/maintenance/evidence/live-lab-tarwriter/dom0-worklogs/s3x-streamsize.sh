# s3x (extra, NOT requested): size and tar listing of the same two streams as check 1 (same command, piped to wc -c / tar -tvv)
: begin s3x; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
RUN='import os, runpy, sys; os.getpid = lambda: 4242; f = sys.argv.pop(1); sys.argv[0] = f; runpy.run_path(f, run_name="__main__")'
sudo python3 -c "$RUN" ~/tw-live/tarwriter.py.stock --override-name=private.img "$V" | wc -c
sudo python3 -c "$RUN" ~/tw-live/tarwriter.py --override-name=private.img "$V" | wc -c
sudo python3 -c "$RUN" ~/tw-live/tarwriter.py --override-name=private.img "$V" | tar -tvvf -
echo "pipestatus=${PIPESTATUS[*]}"
: end s3x; date -u +%FT%T.%3NZ
