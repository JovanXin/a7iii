#!/bin/zsh
# master_pack.sh OUT [VERSION] : the master pack (owner, 24 Dec 2026).
# Base = the 12 camera-tested mods of github.com/abetllacer/a7iii-mods-private, final_update_v2 of 22 Dec 2026, byte for byte, except the ones that lie repaired in dev/master/NAME.mod
# (smallest patch for a fault seen on real cameras). Behind them our own mods, which never ran on a real camera.
# OUT      : our loader (48 places) and our guard, all mods
# OUT_old  : the author's loader AND the author's guard, both proven on real cameras, 16 places: their 12 mods, none repaired, and four of ours (MASTER_FOUR)
L=/Users/jovanxin/a7iii-lab; OUT=${1:?where to}; OUT=${OUT:A}; V=${2:-master}
ALL=(Pro422Advanced CinemaHUD Face120p FilmSims3D RecipeLab ArriCurves MenuTouchFull Sixk2430 ModsTabLook OpenGate7M3 FalseColor FnTiles)
OURS=(ShotLab PreCapture MultiShot FocusLab FrameLab ExpoLab MotionLog LongClips WiFiSync RawProbe RearLcd60fps SLog3Ext SilentShutterUnlock Hdmi4kInfo EncoderModes HdProbe ButtonC1 ButtonC2 ButtonC3 ButtonTrash ${=MASTER_MORE})
FIX=($L/dev/master/*.mod(N:t:r)); FOUR=(${=MASTER_FOUR:-ShotLab PreCapture FocusLab WiFiSync}); keep=(${ALL:|FIX}); drop=(${OURS:|FOUR}); drop=(${^drop}.mod)
# ours on the pages behind the author's: first what only draws on the screen or listens, then what presses the shutter or moves the focus, last what changes Sony's tables, the camera buttons (they drive the mods before them) and the test tools
export LAB_ORDER="FrameLab ExpoLab FocusLab MotionLog ShotLab PreCapture MultiShot LongClips WiFiSync RearLcd60fps SLog3Ext SilentShutterUnlock Hdmi4kInfo EncoderModes ButtonC1 ButtonC2 ButtonC3 ButtonTrash ${MASTER_MORE} HdProbe RawProbe"
LAB_BEHIND=1 LAB_FIX=$L/dev/master LAB_KEEP="$keep" zsh $L/tools/lab_pack.sh $OUT $V || exit 1
LAB_BEHIND=1 LAB_KEEP="$ALL" LAB_CORE=author16 LAB_GUARD=author LAB_DROP="$drop" zsh $L/tools/lab_pack.sh ${OUT}_old $V-old
