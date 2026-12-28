# Master pack: load it, test it, use it

One pack with everything: the 12 mods of the repository you sent me, each of them tested on a real camera by its author, and behind them 16 more. You load it with `~/a7iii-mods/load-mod.sh master`.

- **Pages 1 and 2 of the MODS tab:** the author's 12 mods. Eleven are exactly the author's files. In Cinema HUD one fault is repaired: the red recording frame now goes away after a recording.
- **Pages 3 to 5:** the new ones. They are all OFF until you switch them on. **None of ours has run on a real camera yet.** Only Rear LCD 60fps and S-Log3 Ext have, on their author's A7 III.

## How safe is this?

Nobody can promise zero risk. This is what protects your camera:

- Mods live only in the camera's working memory. They are never written into the camera's own software. A battery-out reset removes everything (steps below).
- Before it sends anything, the loader checks for the right camera, the right firmware (4.04) and intact files. Afterwards it checks that the camera's own settings files are unchanged.
- What can really happen: the camera freezes or restarts, or a clip is broken. The battery-out reset ends a freeze.

**Four rules:**

1. Never unplug the cable and never take the battery out **while it loads or while it records**.
2. Full battery. A card without photos you need.
3. **One mod at a time.** Switch it OFF before you try the next one.
4. If anything is odd: stop, connect the cable, run `~/a7iii-mods/load-mod.sh logs`, and only then do the battery-out reset. The logs are gone after it.

**Battery-out reset:** camera off, cable out, battery out. Turn the power switch to ON for 5 seconds, then OFF. Wait 10 seconds. Battery in, camera on. Now it is a normal Sony again. Switching it off is not enough: that is only standby, the mods stay.

## Step 0: the monitor app, without any mod

This changes nothing in the camera's memory, so start here.

1. MENU, Setup, **USB Connection: PC Remote**. If the line is grey: MENU, Network, **Ctrl w/ Smartphone: Off**.
2. Plug the camera into the Mac and switch it on.
3. Open **A7 Monitor** in `~/a7iii-mods/app`, menu **Connection**, **USB cable**.
4. No picture after ten seconds? Quit Photos, Image Capture and Sony's Imaging Edge, unplug, plug in again.

- [ ] Do you see the live picture?
- [ ] Does the ISO on the camera change when you change it in the app?
- [ ] Tab **Sets**, **HDR**, **Start**: do you get a finished picture, and are your settings back afterwards?

## Step 1: check, nothing is sent

1. Do the battery-out reset once, so that the camera starts clean. Full battery in.
2. Take the memory cards out.
3. Camera on. MENU, Network, **Bluetooth Settings**, **Bluetooth Function: Off**. MENU, Setup, **USB Connection: Mass Storage**.
4. Plug it straight into the Mac, not through a hub. In Terminal, run `~/a7iii-mods/load-mod.sh check`. It only looks. If something is wrong it says what to do.

## Step 2: the author's pack alone

This is the pack that ran on the author's camera, with the author's loader. It shows whether loading works on **your** camera, before anything of ours is in it.

1. Close the camera's menu. Run `~/a7iii-mods/load-mod.sh v2`, enter your Mac password, type `YES`.
2. Do not touch the camera until it says **INSTALLED**. It can take a minute.
3. Unplug the cable. Put the card in.
4. Press **MENU** once and close it again. That starts the mods.
5. MENU, last tab: it is now called **MODS**.

- [ ] Is the MODS tab there, with two pages? The right side of the wheel shows the next one.
- [ ] Movie mode, record 10 seconds: is there a red frame? With this pack it may stay on the screen afterwards. That is the fault we repaired.
- [ ] Photo mode: do the electronic level and the exposure display still move? After the author's loader the screen can stand still. If so: battery-out reset, load again, and keep your hands off the camera until it is finished.

All good? Do the **battery-out reset**. Only one pack fits at a time.

## Step 3: the master pack

1. Cards out. Run `~/a7iii-mods/load-mod.sh check`, then `~/a7iii-mods/load-mod.sh master`. Password, `YES`, hands off until it says **INSTALLED**.
2. Unplug, card in, press **MENU** once and close it.
3. MENU, MODS: five pages. Cinema HUD, False Color, Fn Tiles and Mods Tab Look are ON, all others OFF.
4. Use the camera for five minutes without switching anything on: a few photos, a clip, playback, off and on again.

**If it says the camera could not be paused (-92 or -96):** nothing was changed. Do the battery-out reset and try once more. The second time, use `~/a7iii-mods/load-mod.sh master-old`: the 12 mods and four of ours with the author's loader.

## Step 4: pages 1 and 2, in this order

One at a time, a 10-second test clip for each, and look at the clip on the Mac: the MODS page can say ON although a recording mod did not start.

| Order | Mod | Set this first | Look at |
|---|---|---|---|
| 1 | Cinema HUD, False Color | nothing, they are ON. Leave **Frame Blink** Off | red frame while recording, gone afterwards |
| 2 | Fn Tiles | once: MENU, Camera Settings2, **Function Menu Set**: put **Drive Mode**, **Flash Mode** and **Wireless Flash** into the menu | movie mode, Fn: the tiles False Color, Guides and Grid |
| 3 | Full Touch Menu | Touch Operation On | the menus react to your finger |
| 4 | Arri Curves | a Picture Profile with S-Log3 (PP8 or PP9) | the picture changes; Film Sims 3D and Recipe Lab stay OFF |
| 5 | Face Track 120p | XAVC S HD 120p, **Face/Eye Prty in AF: On**, **Face Dtct Frame Dsp.: On** | a frame on the face. None? Change the Record Setting and back |
| 6 | Pro 422 Advanced | movie mode, NTSC. **XAVC S 4K, 24p or 30p, 100M**. Set the line **HD 60p** to **Stock** if you only want 4K | the clip is 4:2:2 10-bit. The camera itself plays it with glitches, the Mac does not |
| 7 | 6K 24p/30p | Pro 422 and Open Gate OFF. **XAVC S HD, 24p or 30p, 50M**. Then ON, power switch OFF, 5 seconds, ON | never choose 4K while it is ON. After switching it OFF: power OFF, 5 seconds, ON again |
| 8 | Open Gate 3:2 | see the next section | |
| 9 | Recipe Lab, then Film Sims 3D | the other colour mods OFF | their author sometimes saw a restart with these. Our loader repairs a likely cause, but only your camera can show it |

**Check a clip for damaged frames:** in Terminal type `~/a7iii-mods/check-clip.sh`, a space, drag the clip in, press Return. It takes about as long as the clip runs. For Pro 422, film a brick wall or leaves for a minute.

## Open Gate 3:2: five rules

It works in **4K 24p** only, and the camera must be set to **NTSC**. Changing PAL/NTSC means formatting the card: copy your clips first.

1. MENU, File Format **XAVC S 4K**, Record Setting **24p 100M**. 6K, Face Track 120p and Rear LCD 60fps are OFF.
2. Switch it ON **and OFF only from Playback**: press **Playback**, MENU, MODS, Open Gate 3:2. Never from movie mode: pressed OFF there, it says OFF and stays in the camera.
3. Trust the picture, not the menu line. With **LV Desqueeze: Top** the picture touches the upper edge: Open Gate is in. Black bars above and below: it is out.
4. After every power switch OFF and ON, press **Playback** once, then half-press the shutter, then record. Otherwise the clip gets a black strip at the bottom.
5. The line says OFF but the picture is still at the top? Playback, MODS, Open Gate ON, then OFF. Still there: battery-out reset.

In the viewfinder and on HDMI the picture stays squeezed. The file is 3840 x 2160 and tagged as 3:2. If your editor shows it squeezed, stretch the height to 118.5 %.

**25p (PAL) and Full HD:** neither is possible with this version. In 25p the full height does not fit into the sensor's time for one picture; about 96 % might, but nobody has tried it. For Full HD there is a plan on paper. **HD OpenGate Probe** on page 5 collects the missing numbers.

## Step 5: pages 3 to 5, from harmless to daring

- [ ] **Frame Lab** ON. White frames for 35, 50 and 85 mm?
- [ ] **Expo Lab** ON. Does the line at the bottom move when you turn the exposure?
- [ ] **Focus Lab** ON, focus on something 1 m away. Does the box say about 1 m?
- [ ] **Motion Log**, steps below: the 10-second clip with a 90 degree turn. Does the line at the top say `MOTION` and a number per second?
- [ ] **Shot Lab**, Photo series, 3 shots. Three photos?
- [ ] **Shot Lab**, HDR bracket, 5 shots, 2 EV. Is your own exposure back at the end?
- [ ] **Shot Lab**, Focus stack, 5 shots, something real at 0.5 m. Does the focus move, and does it come back?
- [ ] **Shot Lab**, Bulb timer, 1 minute. Does it end by itself?
- [ ] **Shot Lab**, Focus pull in movie mode. Does the focus travel smoothly?
- [ ] **Pre-Capture**, steps below, with a clock or running water. Are photos from before your press on the card?
- [ ] **Multi Shot**, 4 photos, in a dim room. Compare with a normal photo at 100 %.
- [ ] **Long Clips** ON, record something unimportant for 35 minutes. Does it go past 29:50, and does the clip play to its end on the Mac?
- [ ] **Wi-Fi Sync**, steps below. Does the box show an address, and do photos arrive?
- [ ] **A7 Monitor on the phone**, steps below. Do green focus frames sit on the right things?
- [ ] **HDMI 4K Info** and **Encoder Modes**, only if you need them, steps below.
- [ ] Connect the cable and run `~/a7iii-mods/load-mod.sh logs`. Send me what did not work.
