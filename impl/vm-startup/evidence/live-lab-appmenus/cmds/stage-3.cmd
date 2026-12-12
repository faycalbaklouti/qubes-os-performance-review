: perf2b2-appmenus-lab2 stage-3
cd /tmp/perf2b2-appmenus-lab2 && S=$(sha256sum < in.tgz | cut -d' ' -f1) && echo "in.tgz $S" && [ "$S" = 8b46bc1b5024214fd3bb7ad42176410fe6ccad921fedc985c3ac4227ba1327f6 ] && echo "TGZ_OK" || echo "TGZ_MISMATCH"
if [ -e /home/user/appmenus-live ]; then echo "STOP: /home/user/appmenus-live exists"; else mkdir /home/user/appmenus-live && tar -xzf /tmp/perf2b2-appmenus-lab2/in.tgz -C /home/user/appmenus-live --no-same-owner && chown -R user:user /home/user/appmenus-live && echo "extracted"; fi
cd /home/user/appmenus-live && command ls -la && sha256sum live-check.sh live-check-perf2b2.sh qubesappmenusext-__init__.py.r1-release4.3
