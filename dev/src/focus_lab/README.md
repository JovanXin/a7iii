# Focus Lab

Focus tools for the Sony A7 III (ILCE-7M3) with firmware 4.04. Lives in the camera's memory only: take the battery out and
it is gone. It is OFF until you switch it on.

**It has never run on a real camera or with a real lens.** It was tried in simulated tests and in a virtual camera that has
no lens. What only your camera can show is listed at the end.

- **Distance and sharpness on the picture**: how far away the focus is, from where to where the photo will be sharp, and the
  hyperfocal distance for the lens and aperture you are using.
- **One button to infinity** or to the hyperfocal distance. Focus stays there until you press the same button again; then
  your AF is back. For stars and landscapes.
- **Single focus steps** on a second button, to fine-tune a star.

## Switch it on

1. Load the pack from the Mac and wait until the camera shows the live view again.
2. Press **MENU**.
3. Turn the control wheel, or press its right side, until the last tab **MODS** is open.
4. Press the lower side of the wheel until **Focus Lab** is marked. Press the **centre button**: its page opens.
5. **Mod Status** is marked. Press the **centre button**: it says ON.
6. Press **MENU** until the live view is back. The box is on the picture.

To change something: steps 2 to 4, mark a line, press the centre button until the choice you want is there.
To switch it off: steps 2 to 5; Mod Status says OFF. If focus was being held, your AF comes back.

## What the box says

`3.42 M   2.81 - 4.39   HYPER 15.0` (a 50 mm lens at f/5.6)

- **3.42 M**: distance from the sensor to where the lens is focused. The infinity sign means infinity.
- **2.81 - 4.39**: everything between these two distances is sharp. Close up it says `DEPTH 9.0 MM` instead.
- **HYPER 15.0**: focus here and everything from half that distance to infinity is sharp.

The left edge is orange while the mod moves focus or holds it.

## One button to infinity and back

Do this once:

1. Choose a button. The **trash button** is a good one; Sony calls it Custom Button 4. It must not do anything else, so press
   **MENU** and go to the second tab (camera with a small 2), page 8 of 9, **Custom Operation1**.
2. Open **Custom Key**, the first line, the one with the photo symbol. Mark **Custom Button 4** and press the centre button.
3. Press the right side of the wheel until the page says **Others**. Choose **Not set** with the centre button. Movie mode
   follows this by itself, unless you gave the button something else in the movie list one line below.
   (In playback the trash button deletes photos as always.)
4. In Focus Lab's page set **Go button** to the same button, **Go to** to Infinity or Hyperfocal, and Mod Status to ON.
5. If the lens has an AF/MF switch, leave it on **AF**. The camera itself may be on any AF mode.

Then, on the live view:

1. Press the button. The box says GOING TO INFINITY, then **AT INFINITY - HELD IN MF**.
2. Take as many photos as you like. Half presses do not refocus.
3. Press the button again: **AF IS BACK**, in the mode you had before.

A half press, the button itself, MENU, playback or the power switch stops the lens on its way, and AF comes back.

## Fine-tune a star

1. Set **Step button** to another button (Sony's setting for it on "Not set" too), **Step size** to 1.
2. Go to infinity as above. Magnify the star with Sony's focus magnifier if you like.
3. Press the Step button **shortly**: one step closer. **Hold** it: one step farther every 0.4 seconds.
4. The box counts, for example `2 STEPS CLOSER`, and says `BACK WHERE IT WAS` when you are at the start again.

It also works without the Go button when the camera is on MF.

## Settings

| Line | Choices (first setting in bold) |
|---|---|
| Show | **Always**, Half press (and 3 seconds after), When it changes (3 seconds), Off. Messages come in any case |
| Units | **Meters**, Feet |
| Sharpness | **Normal 0.030 mm**: the usual table value. Strict 0.020 mm: for big prints. Pixel 0.012 mm: sharp at 100 % on the Mac. In APS-C mode 0.020, 0.013 and 0.012 mm |
| Position | **Low**, Bottom, Top |
| Go button | **Off**, C1, C2, C3, Trash |
| Go to | **Infinity**, Hyperfocal |
| Step button | **Off**, C1, C2, C3, Trash |
| Step size | **1 finest**, 2, 3, 4 |

## What the box can say

| Text | What to do |
|---|---|
| NO DISTANCE FROM THIS LENS | The lens does not tell the camera where it is focused (old or adapted lenses). Infinity still works if the lens has a motor |
| SET LENS SWITCH TO AF | The lens's own AF/MF switch is on MF: the camera cannot move it then |
| LENS DID NOT MOVE | No focus motor, or something blocks it |
| THE LENS STOPS BEFORE THAT | A distance limiter on the lens is on (FULL is right) |
| NOT NOW: SHOT LAB IS RUNNING (or MULTI SHOT, PRE-CAPTURE) | That mod is taking photos or moving the lens; press again when it is done. In movie mode Shot Lab keeps the lens for itself as long as its Mode is **Focus pull**: choose another Mode there |
| NOT WHILE RECORDING | The Go button does nothing during a video |
| STEPS NEED MF | Go to infinity first, or set the camera to MF |
| FOCUS REFUSED - CODE n | Sony's software said no; the number is for the log |
| STILL IN MF - SET AF YOURSELF | The camera did not take the AF mode back after three tries |

## Good to know

- The distances are what the lens tells the camera. Many lenses are 5 to 10 % off, more at the far end, and what they call
  infinity can lie a little beyond the stars. That is what the steps are for.
- Hyperfocal: the mod stops at the wanted distance or a little beyond it (usually less than 8 %), never nearer.
- Taking the **battery** out while focus is held can leave the camera on MF: set AF yourself then. The power switch is fine:
  AF comes back.
- If you choose an AF mode yourself while focus is held, the mod notices and lets go.
- While focus is only held, Shot Lab, Pre-Capture and Multi Shot work as usual. So for stars: go to infinity first, then use Shot Lab's
  bulb timer or photo series.
- With the lens's zoom ring, focus is not followed: press the button twice after zooming.
- Shot Lab's box is one line below, Pre-Capture's box pushes this one up a line.
- The box is only on the screen, never in the photo or the video. It is gone in MENU, in the Fn menu and in playback. It
  stays on the small pages that the left and right side of the wheel open (Drive Mode, ISO) and does no harm there.
- On the black information screen (DISP) the box covers the Picture Profile tile: set Position to **Top** if you use that one.

## If something looks wrong

- **ERR** behind the name in the MODS list: the camera's software is not the one this mod knows, or another mod is in the
  way. Nothing was changed. Press the centre button once to clear it.
- Wrong distance, or focus goes the wrong way: switch the mod OFF and send the log, `/tmp_bt/mods/focus_lab.log` (the pack's
  `logs` command fetches it). `fl_first`, `fl_half`, `fl_go`, `fl_there` hold what the lens reported at that moment: its
  position, step unit, near and far end, distance code, distance in mm, aperture x 100, focal length in 0.1 mm.

## How it was tested

- **Simulated tests**, 22 of them, with Sony's own 4.04 program files and a made-up camera and lens: the distances against a
  second calculation, every setting and message, refusals, lost commands, the power switch and a menu in the middle, OFF at
  any moment. An independent review then found three faults (your AF mode forgotten when the lens was already at infinity, the box
  drawn over the photo you just took, a held Step button that went on during a photo). All are repaired and have their own tests;
  480 random users found nothing more.
- **Virtual camera** (Sony's real 4.04 software running on the Mac, without a lens): the settings page with every choice, the
  box in P, A, S, M and Movie, a half press and a photo while it is ON, the Go button with and without Shot Lab, OFF in the
  middle of a move. Afterwards the camera's program is unchanged.
- There a small program played the lens: it moved after every step that the camera's focus computer had really received.
  Infinity took 8 steps, from big to small, and ended exactly on the mark. The second press gave AF back, each AF mode as
  the one it was. The same in photo and in movie mode. Six minutes ON without a restart.

**Only your camera can show** (in this order, five minutes):

1. Lens on AF, Show "Always". Focus on something 1 m and 3 m away (measure from the sensor mark on the camera). Is the
   distance about right? Does it change when you turn the focus ring in MF?
2. Go button, Infinity: does the lens go to infinity and not to the close end? Is a far building sharp?
3. The same button again: is the AF mode the one you had?
4. Go to Hyperfocal at 24 to 35 mm, f/8: does it stop there within a few seconds?
5. Step button in MF: is a short press really "closer"? How big is a step?
6. Hold focus, switch the camera off and on: is AF back?

## Left out, and why

- **AF limiter** ("only focus between here and there"): the A7 III has the commands, but its software only looks at them for
  some adapters. With E-mount lenses they would change nothing.
- **Trap focus** (the camera shoots when something comes into focus): the camera reports "in focus" (event 0x850c), but
  taking the photo belongs to Shot Lab. Not built.
