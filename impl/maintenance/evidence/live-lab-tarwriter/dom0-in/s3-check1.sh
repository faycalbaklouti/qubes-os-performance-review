# s3 (check 1): the request's lines, verbatim; the pipestatus lines are extras.
: begin s3; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
RUN='import os, runpy, sys; os.getpid = lambda: 4242; f = sys.argv.pop(1); sys.argv[0] = f; runpy.run_path(f, run_name="__main__")'
sudo python3 -c "$RUN" ~/tw-live/tarwriter.py.stock --override-name=private.img "$V" | sha256sum | tee stock.sha
echo "pipestatus=${PIPESTATUS[*]}"
sudo python3 -c "$RUN" ~/tw-live/tarwriter.py --override-name=private.img "$V" | sha256sum | tee patched.sha
echo "pipestatus=${PIPESTATUS[*]}"
cmp -s stock.sha patched.sha && echo CHECK1_PASS || echo CHECK1_FAIL
: end s3; date -u +%FT%T.%3NZ
