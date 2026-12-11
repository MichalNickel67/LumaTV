#!/bin/sh
# Luma TV start-up screen: moves the progress bar on while enigma2 starts.
#
# /usr/bin/enigma2_pre_start.sh (put there by Luma TV) starts this in the background each time
# OpenPLi's enigma2.sh starts enigma2, just after it has shown the 30% picture. It shows 35% ... 70%
# spread over the time the last start-up took to reach its picture settings (OpenPLi keeps those
# times in /etc/enigma2/profile), and it stops well before that point: once enigma2 and its
# Videomode plugin set up the picture, a picture sent to the video decoder at the same moment can
# leave it with no picture or sound until the box restarts (seen on a Zgemma H9S, OpenPLi 9.2).
# Luma TV stops this script if it's still going when enigma2 loads it.

DIR=${0%/*}
SHOW=/usr/bin/showiframe
PIDFILE=/tmp/lumatv_progress.pid
PROFILE=/etc/enigma2/profile

[ -x "$SHOW" ] || exit 0
[ -f "$DIR/step_70.mvi" ] || exit 0

# only one of these at a time (enigma2.sh starts enigma2 again after a crash)
if [ -f "$PIDFILE" ]; then
	old=$(cat "$PIDFILE")
	case "$(tr '\0' ' ' < "/proc/$old/cmdline" 2>/dev/null)" in
		*progress.sh*) kill "$old" 2>/dev/null ;;
	esac
fi
echo $$ > "$PIDFILE"
# take the pid file away on the way out, unless a newer one has written its own there
trap '[ "$(cat "$PIDFILE" 2>/dev/null)" = "$$" ] && rm -f "$PIDFILE"' EXIT
trap 'exit 0' TERM INT

# a tenth of a second (OpenPLi's busybox has usleep)
if command -v usleep >/dev/null 2>&1; then
	pause() { usleep 100000; }
else
	pause() { sleep 0.1 2>/dev/null || sleep 1; }
fi

# NOW = hundredths of a second since the box started
now() {
	read up rest < /proc/uptime
	whole=${up%.*}
	frac=${up#*.}
	frac=${frac#0}
	NOW=$(( whole * 100 + frac ))
}

# when the last start-up reached its picture settings (seconds after its Python started)
avswitch=""
if [ -f "$PROFILE" ]; then
	while read seconds id; do
		if [ "$id" = "AVSwitch" ]; then
			avswitch=$seconds
			break
		fi
	done < "$PROFILE"
fi

# finish at 80% of that (enigma2's own start comes on top), between 4 and 25 seconds. When only enigma2
# restarts (the box has been on for a while) it starts quicker than after switching on, and the last
# start-up may have been the slower kind, so then finish at 55%.
now
if [ $NOW -gt 12000 ]; then
	share=55
else
	share=80
fi
stop=600
case "$avswitch" in
	[0-9]*.[0-9]*)
		whole=${avswitch%.*}
		frac=${avswitch#*.}000
		frac=${frac%${frac#??}}
		frac=${frac#0}
		stop=$(( (whole * 100 + frac) * share / 100 ))
		;;
esac
[ "$stop" -lt 400 ] && stop=400
[ "$stop" -gt 2500 ] && stop=2500

now
start=$NOW
step=1
while [ $step -le 8 ]; do
	due=$(( start + stop * step / 8 ))
	now
	while [ $NOW -lt $due ]; do
		pause
		now
	done
	percent=$(( 30 + 5 * step ))
	[ -f "$DIR/step_$percent.mvi" ] && "$SHOW" "$DIR/step_$percent.mvi"
	step=$(( step + 1 ))
done
exit 0
