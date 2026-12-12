#!/bin/sh
# Luma TV start-up screen. The enigma2_pre_start.sh that Luma TV 1.4.13 put in /usr/bin starts this; the
# progress bar is boot/progress.py now, so this hands over to it. (From 1.4.14 Luma TV's own
# enigma2_pre_start.sh starts progress.py itself; this stays for the first start after an update.)
for py in /usr/bin/python3 /usr/bin/python; do
	if [ -x "$py" ]; then
		exec "$py" "${0%/*}/progress.py"
	fi
done
exit 0
