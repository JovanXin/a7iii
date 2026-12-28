# The big pack: load it, test it, use it

One pack with everything: the 12 mods of the repository you sent me, each of them tested on a real camera by its author, and 20 more. The camera lists them in alphabetical order.

**The easy way: the app A7 Mods** in `~/a7iii-mods/app`. It sees the camera, says what is still missing, loads the pack you choose and tells you what to press next. It also sets the buttons, your looks and which mods are on right after loading. The Terminal commands below do the same loading without the app.

**Pictures of every mod**, with one line each and who made it: [A7 III mods](https://claude.ai/artifact/VtvmRVcwjeaJniu4cWx6TT). Only you can open this page until you share it.

- **The author's 12 mods.** Eleven are exactly the author's files. In Cinema HUD one fault is repaired: the red recording frame now goes away after a recording. The same repair has worked on another person's A7 III; this build of it has only run in the simulated camera.
- **20 new ones.** They are all OFF until you switch them on. **None of ours has run on a real camera yet.** Only Rear LCD 60fps and S-Log3 Ext have, on their author's A7 III.

## How safe is this?

Nobody can promise zero risk. This is what protects your camera:

- Mods live only in the camera's working memory. They are never written into the camera's own software. A battery-out reset removes everything (steps below).
- Before it sends anything, the loader checks for the right camera, the right firmware (4.04) and intact files. Afterwards it checks that the camera's own settings files are unchanged.
- What can really happen: the camera freezes or restarts, or a clip is broken. The battery-out reset ends a freeze.
- **One exception: Recipe Lab.** A recipe changes normal camera settings: Creative Style, white balance, Picture Effect and DRO. They stay, even after a battery-out reset, and OFF sets factory values, not the ones you had. Write yours down first.

**Four rules:**

1. Never unplug the cable and never take the battery out **while it loads or while it records**.
2. Full battery. A card without photos you need.
3. **One mod at a time.** Switch it OFF before you try the next one.
4. If anything is odd: stop, connect the cable, run `~/a7iii-mods/load-mod.sh logs`, and only then do the battery-out reset. The logs are gone after it.

**Battery-out reset:** camera off, cable out, battery out. Turn the power switch to ON for 5 seconds, then OFF. Wait 10 seconds. Battery in, camera on. Now it is a normal Sony again. Switching it off is not enough: that is only standby, the mods stay.

## Where you are

On 25 December at 00:35 the author's 12 mods went into your camera: INSTALLED, and the camera's own settings files were unchanged. **None of ours was in that pack.** If the battery has been out since then, the 12 are gone again and the camera is a normal Sony; that is fine. Loading works on your camera, so go straight to step 3, the big pack.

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

1. Close the camera's menu. In Terminal, run `~/a7iii-mods/load-mod.sh v2`, enter your Mac password (nothing shows while you type), then type `YES`.
2. Do not touch the camera until it says **INSTALLED**. It can take a minute.
3. Unplug the cable. Put the card in.
4. Press **MENU** once and close it again. That starts the mods.
5. MENU, last tab: it is now called **MODS**.

- [ ] Is the MODS tab there, with two pages in alphabetical order? The right side of the wheel shows the next one.
- [ ] Movie mode, record 10 seconds: is there a red frame? With this pack it may stay on the screen afterwards. That is the fault we repaired.
- [ ] Photo mode: do the electronic level and the exposure display still move? After the author's loader the screen can stand still. If so: battery-out reset, load again, and keep your hands off the camera until it is finished.

**With this pack, some mods must not be switched OFF while the camera runs:** Film Sims 3D, Recipe Lab (choose the first look instead) and Wi-Fi Sync while a photo is being saved. Open Gate, Face Track 120p, Pro 422 Advanced and 6K never while recording. The big pack's loader repairs the likely cause of the restarts, but only your camera can prove it.

All good? Do the **battery-out reset**. Only one pack fits at a time.

## Step 3: the big pack

1. Battery-out reset first, so that the author's 12 are out of the camera. Cards out.
2. Camera on, Bluetooth off, **USB Connection: Mass Storage**, as in step 1. Close the menu and plug it into the Mac.
3. Open **A7 Mods**, page **Load**, **Big pack**, and follow the list. **Load into the camera** opens a Terminal window: type your Mac password there and press Return. Nothing shows while you type. If macOS asks whether "Terminal" may access files on a removable volume, click **Allow**; that is the camera. Then go back to A7 Mods. Hands off until it says **The mods are in the camera.**
   Without the app: open Terminal, run `~/a7iii-mods/load-mod.sh check`, then `~/a7iii-mods/load-mod.sh master`. Password, `YES`. Hands off until it says **INSTALLED**.
4. Unplug, card in, press **MENU** once and close it.
5. MENU, MODS: six pages, all mods in alphabetical order. Cinema HUD, False Color, Fn Tiles and Mods Tab Look are ON, all others OFF.
6. Use the camera for five minutes without switching anything on: a few photos, a clip, playback, off and on again.

**If it says the camera could not be paused (-92 or -96):** nothing was changed. Do the battery-out reset and try once more. The second time, use `~/a7iii-mods/load-mod.sh master-old`: the 12 mods and four of ours with the author's loader.

## Step 4: the author's 12, in this order

One at a time, a 10-second test clip for each, and look at the clip on the Mac: the MODS page can say ON although a recording mod did not start.

| Order | Mod | Set this first | Look at |
|---|---|---|---|
| 1 | Cinema HUD, False Color | nothing, they are ON. Leave **Frame Blink** Off | red frame while recording, gone afterwards |
| 2 | Fn Tiles | once: MENU, Camera Settings2, **Function Menu Set**: put **Drive Mode**, **Flash Mode** and **Wireless Flash** into the menu | movie mode, Fn: the tiles False Color, Guides and Grid |
| 3 | Full Touch Menu | Touch Operation On | the menus react to your finger |
| 4 | Arri Curves | a Picture Profile with S-Log3 (PP8 or PP9) | the picture changes; Film Sims 3D and Recipe Lab stay OFF |
| 5 | Face Track 120p | XAVC S HD 120p, **Face/Eye Prty in AF: On**, **Face Dtct Frame Dsp: On** | a frame on the face. None? Change the Record Setting and back |
| 6 | Pro 422 Advanced | movie mode, NTSC. **XAVC S 4K, 24p or 30p, 100M**. Set the line **HD 60p** to **Stock** if you only want 4K | the clip is 4:2:2 10-bit. The camera itself plays it with glitches, the Mac does not |
| 7 | 6K 24p/30p | Pro 422 and Open Gate OFF. **XAVC S HD, 24p or 30p, 50M**. Then ON, power switch OFF, 5 seconds, ON | never choose 4K while it is ON. After switching it OFF: power OFF, 5 seconds, ON again |
| 8 | Open Gate 3:2 | see the next section | |
| 9 | Recipe Lab, then Film Sims 3D | the other colour mods OFF. Before Recipe Lab, write down your Creative Style, white balance, Picture Effect and DRO. Left and right change the look | their author sometimes saw a restart with these. Our loader repairs a likely cause, but only your camera can show it |

**Check a clip for damaged frames:** in Terminal type `~/a7iii-mods/check-clip.sh`, a space, drag the clip in, press Return. It takes about as long as the clip runs. For Pro 422, film a brick wall or leaves for a minute.

## Open Gate 3:2: five rules

It works in **4K 24p** only, and the camera must be set to **NTSC**. Changing PAL/NTSC means formatting the card: copy your clips first.

1. MENU, File Format **XAVC S 4K**, Record Setting **24p 100M**. 6K, Face Track 120p and Rear LCD 60fps are OFF.
2. Switch it ON **and OFF only from Playback**: press **Playback**, MENU, MODS, Open Gate 3:2. Never from movie mode: pressed OFF there, it says OFF and stays in the camera.
3. Trust the picture, not the menu line. With **LV Desqueeze: Top** the picture touches the upper edge: Open Gate is in. Black bars above and below: it is out.
4. After every power switch OFF and ON, press **Playback** once, then half-press the shutter, then record. Otherwise the clip gets a black strip at the bottom.
5. The line says OFF but the picture is still at the top? Playback, MODS, Open Gate ON, then OFF. Still there: battery-out reset.

In the viewfinder and on HDMI the picture stays squeezed. The file is 3840 x 2160 and tagged as 3:2. If your editor shows it squeezed, stretch the height to 118.5 %.

**25p (PAL) and Full HD:** neither is possible with this version. In 25p the full height does not fit into the sensor's time for one picture; about 96 % might, but nobody has tried it. For Full HD there is a plan on paper. **HD OpenGate Probe** collects the missing numbers.

## Step 5: the new ones, from harmless to daring

- [ ] **Button C1** on **False Color** (free the button first, see "Buttons"). Does a press switch the colours on and off?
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

## A7 Monitor: live picture, controls and photo sets

A free monitor app: false color, zebra, peaking, waveform, parade, vectorscope, histogram, looks from `.cube` files, zoom, desqueeze, frame guides, and the camera's own settings. It is in `~/a7iii-mods/app`. By cable it has met your camera: live picture, settings, recording and the focus search came through. The photo sets, changing ISO or aperture from the app, and the way over Wi-Fi have only met pretend cameras. By cable on the Mac: see step 0. Set USB Connection back to **Mass Storage** before you load mods.

**New: photo sets** (tab **Sets**, Mac with cable). Choose a kind, press **Start**. The app sets the camera, takes the photos, fetches them, merges them and puts your settings back. HDR, focus stack, both together, long exposure, low noise, high resolution, empty street, light trails, star trails, graduated filter, panorama, multiple exposure, time-lapse, and from a finished burst: action and the sharpest ones. After a focus stack, **Choose what is sharp** lets you tap the nearest and the farthest thing. Everything lands in `Pictures/A7 Monitor`.

**New: live effects** (tab **Live**, on every device). Long exposure, light trails, a brighter night view, all in focus, an earlier picture as a ghost, a trigger for movement, and the last 10 seconds to go back to. **Save still** keeps what you see.

**New: the camera's own autofocus in the app.** What you see depends on the connection:

| Connection | Autofocus in the app |
|---|---|
| Phone or computer straight to the camera, with **Wi-Fi Sync** | the camera's own focus frames, faces, eyes and the tracked object. Green = in focus, yellow = searching, white = found |
| USB cable | a big sign: In focus, Focusing or No focus. Sony does not send its focus frames over the cable, so the app measures by itself where the picture is sharp and draws green squares there (setting **Green squares where it is sharp**) |
| Sony's Wi-Fi without the mod | nothing |

The app also finds faces and eyes by itself.

**By cable, on an iPhone or iPad with USB-C. No mods needed.** For the iPad, AirDrop `A7 Monitor iPad.zip` to it and open it in Apple's free **Swift Playground**. An iPhone needs a Mac with Xcode once. The steps are in `~/a7iii-mods/app/iPhone_iPad.md`.

**On a phone, straight from the camera, without a computer:**

1. MENU, **MODS**, **Wi-Fi Sync**: **Network: Sony remote**, then **Mod Status: ON**.
2. MENU, Network, **Ctrl w/ Smartphone: On**, then **Connection**. The camera shows a QR code; the trash button changes it into the network's name and password.
3. On the phone join `DIRECT-xxxx:ILCE-7M3` with that password. If the phone says that there is no internet, stay in it.
4. Open `192.168.122.1:8765/monitor` in the browser.

**On a phone, through the Mac:** in the Mac app, menu **Phones**, **Allow Phones and Tablets**, then **Show QR Code**. Scan it with the phone and type the PIN.

## Buttons: C1, C2, C3 and trash do what you want

Four mods, **Button C1**, **Button C2**, **Button C3** and **Button Trash**, give each of these buttons one job: the next film look, the next recipe, False Color, frame guides, or a mod on and off.

**Once: free the button in Sony's menu.**

1. MENU, second tab, page 8, **Custom Operation1**, first line **Custom Key** (photo symbol).
2. **Custom Button 1** is C1, **2** is C2, **3** is C3, **4** is the trash button. Centre button, then press the right side of the wheel until the last page, **Others**. Choose **Not set**.
3. Movie mode follows by itself. Only if you once gave the button a job of its own there (second line, film symbol), set it to **Not set** there too.

**Then choose the job.** In the app A7 Mods, page **Buttons**: make **My setup** and load it, and the buttons work right after loading. Or on the camera: MENU, **MODS**, **Button C1**, mark a line, centre button. The picture says `C1 IS NOW: FAVOURITE LOOKS`.

| Job | Short press | Hold for 0.6 seconds |
|---|---|---|
| Favourite looks | the next of your favourite film looks, up to 12 | look off; again: back on |
| Film look next, Film look back | the next or the one before of all 56 | the same |
| Recipe next, Recipe brand | the next of the 76 recipes, or the next brand | Sony's factory colours; again: the recipe is back |
| False Color | on, off | other colours |
| Guides (movie mode) | the next frame: 1:1, 4:5, 9:16 ... | guides off; again: back on |
| Grid (movie mode) | thirds on, off | the same |
| Curve (S-Log3) | ARRI Classic or S-Cinetone | off; again: back on |
| Shot Lab mode | the next mode | Shot Lab off; again: back on |
| Frame Lab, Expo Lab, Focus Lab, Pre-Capture, Multi Shot | that mod on, off | the same |

- The answer stands on the picture for 1.5 seconds, for example `C1 LOOK 17/56: PRO NEG STD`. If something does not work right now, it says why.
- While you record, only False Color, Guides and Grid answer.
- **Recipes change your own colour settings for good** (see "How safe is this?"). Film looks do not.
- In playback the buttons keep their Sony jobs: the trash button still deletes photos there.

## Your own looks

In the app A7 Mods, page **Looks**: add a `.cube` file, choose which of the 56 places it takes, make **My setup** and load it. The look is then in Film Sims 3D and can be one of the favourites.

## Pre-Capture: photos from before you pressed

Half-way down, the camera already shoots but saves nothing. Press all the way and the last photos from before the press are saved too.

1. Mode dial on **P, A, S or M**.
2. Drive mode: **Cont. Shooting: Hi**.
3. MENU, Camera Settings2, page 4, **Silent Shooting: On**.
4. MENU, **MODS**, **Pre-Capture**, **Mod Status: ON**. Press MENU until the picture is back.
5. Hold the shutter **half-way**. The box counts and then says `READY: 10 PHOTOS - 1.2 S`: how many photos it has and how far back they go.
6. When it happens, press **all the way** and hold as long as you want more.
7. Let go. The box says how many photos from before and after were saved.

If something is missing, the box says what, for example `NO CARD` or `TURN SILENT SHOOTING ON`. Letting go without pressing saves nothing. Switch the mod off only when the access light is out. "Photos before press" goes from 5 to 30. When the camera's memory is full it keeps as many as fit: JPEG or compressed RAW makes room for more.

## Shot Lab: one press, a whole set

Drive mode **Single Shooting**, tripod, lens on **AF**. MENU, **MODS**, **Shot Lab**, choose the settings, then **Mod Status: ON**. A half press tells you what the next press will do. Another half press or MENU stops a running set.

| Mode | Set it to | Then |
|---|---|---|
| Focus stack | Shots 9, Focus step 2, Steps per shot 1, Farther | focus on the closest point, press once |
| HDR bracket | Shots 5, HDR step 2 EV, dial on P, A, S or M | press once |
| HDR stack | Shots 5 = 15 photos | focus on the closest point, press once |
| Photo series | Shots 9, Pause none | press once |
| Bulb timer | dial on M, shutter speed on BULB, Bulb min 4 | hold half-way for 2 seconds and let go |
| Focus pull | dial on Movie, pull sec 4 | focus on A, trash button; focus on B, trash button; each further press runs there |

- Turn the dial back to **M** before you switch the mod off after an HDR set on M. Otherwise the shutter speed stays changed.
- Finish the photos on the Mac: see the last section.

## Multi Shot: 4 photos in one, inside the camera

For dim light without a tripod. The camera merges them into one JPEG with less noise.

1. Mode dial on **P, A, S or M**, drive mode **Single Shooting**, **File Format: JPEG**. Switch these off: **DRO/Auto HDR** (it is on Auto from the factory), **Picture Profile**, **Picture Effect**, **Silent Shooting**, flash. If one is still on, you get a normal photo and the box says which.
2. MENU, **MODS**, **Multi Shot**, Photos per press **4**, **Mod Status: ON**.
3. The box says `MULTI SHOT: 4 PHOTOS IN 1`. Press and hold still until the box is gone.
4. **Mod Status: OFF** when you are done. If the box says NORMAL PHOTO, it also says why.

**Leave "12 experimental" for last.** In the virtual camera the 12 photos were taken, but the finished picture never came. If that ever happens (the camera keeps writing and the next press does nothing): Multi Shot OFF, then switch the camera off and on. If it does not switch off, take the battery out for a moment.

## Focus Lab: distance, infinity and small steps

The box shows the distance, from where to where the photo is sharp, and the hyperfocal distance: `3.42 M   2.81 - 4.39   HYPER 15.0`.

**One button to infinity**, for stars and landscapes:

1. Free the trash button, only once: MENU, second tab, page 8, **Custom Operation1**, first line **Custom Key** (photo symbol), **Custom Button 4**, centre button. Press the right side of the wheel until **Others** and choose **Not set**.
2. MENU, **MODS**, **Focus Lab**: **Go button: Trash**, **Go to: Infinity**, **Mod Status: ON**.
3. On the picture, press the trash button. The box says `AT INFINITY - HELD IN MF`. Half presses do not refocus now.
4. Press it again: your autofocus is back.

While focus is held you can use Shot Lab's bulb timer or photo series for the stars.

With **Step button: C1** a short press moves the focus one tiny step closer, holding it moves farther. Good for making a star as small as possible.

## Frame Lab: lines that help to frame

MENU, **MODS**, **Frame Lab**, **Mod Status: ON**. It starts with frames for 35, 50 and 85 mm.

- **Which lens next?** Lens lines `35 50 75 85 135`.
- **Instagram portrait:** Picture shape `4:5`, Show the shape `Outside 50%`. Crop on the Mac later.
- **Golden spiral:** Grid `Golden spiral`, then "Turn shape, spiral" until it ends at your subject.

The lines are never in the photo.

## Expo Lab: how the exposure sits

`EV +0.3   HI 1.2%   LO 0.0%   ROOM 0.4   173°`

| Shown | Means |
|---|---|
| EV | brighter (+) or darker (-) than the camera would choose |
| HI, LO | how much of the picture is blown out, how much is black |
| ROOM | how many stops you can still open up |
| 173° | shutter angle in movie mode; orange when it is far from 180° |

**S-Log3 as bright as possible:** open the aperture or take ND off until ROOM is about 0.3 and HI is still 0.0 %.

## Motion Log: the camera's movement, for Gyroflow

While you film, it writes down how the camera turned (gyroscope: left/right, up/down, tilt) and how far the stabilised sensor moved (sideways, up/down). These are the five axes of Sony's stabiliser, one set for every picture. Gyroflow, or DaVinci Resolve with the free Gyroflow plugin, uses them to steady the clip.

1. Switch **SteadyShot** off for clips you want to steady this way.
2. MENU, **MODS**, **Motion Log**, **Mod Status: ON**.
3. Film. The line at the top says `MOTION 60/S`.
4. Stop and wait about 2 seconds until it says `MOTION C0012: 1794`. The file `MOTION/C0012.MLG` is on the card now.
5. On the Mac, with the card in the reader, run `~/a7iii-mods/motion-gyroflow.sh /Volumes/Untitled` (use your card's name). It writes `C0012.gcsv`.
6. In Gyroflow, open the clip, drop the `.gcsv` on it, choose your lens, let it guess the orientation, Auto sync, export.

**The first test, needed once.** Hold still for 3 seconds, turn the camera 90 degrees to the right within about 3 seconds, hold still for 3 seconds, stop. Do it once with SteadyShot off and once with it on. Then run `~/a7iii-mods/motion-gyroflow.sh C0012.MLG --turn 90` with the first file. This measures the scale of Sony's numbers. Send me both `.MLG` files too: they show how often the numbers come.

One set per picture steadies shake from picture to picture. It cannot remove the wobble inside one picture (rolling shutter).

## Long Clips: past 29:50

MENU, **MODS**, **Long Clips**, **Mod Status: ON**. A clip can now run up to 2 hours. Its settings page also offers 1 hour and 13 hours, which is what Sony itself uses for "no limit". The heat warning and the switch-off for heat stay as they are: 4K may stop earlier because of that. MENU, Setup, **Auto Pwr OFF Temp.: High** helps. One hour at 100 Mbps needs about 45 GB.

## Wi-Fi Sync: photos to the Mac or phone, without cable or app

**Once: tell the camera your Wi-Fi.** Without this it opens a network of its own. That works too, but the Mac is then not in your usual network.

1. Put the memory card into the Mac. Open **TextEdit**, choose **Format > Make Plain Text**, and type two lines:
   `network=NAME OF YOUR WI-FI`
   `password=ITS PASSWORD`
2. Save it as **WIFISYNC.TXT** on the card itself, not inside a folder. The password stays readable on this card.

The camera's Wi-Fi is made for 2.4 GHz. If your router shows two names, take the one without "5G" for the camera; the Mac may stay in the other one.

**Each time:**

1. MENU, **MODS**, **Wi-Fi Sync**, **Mod Status: ON**. Press MENU until the picture is back.
2. The box on the screen shows an address and a PIN, for example `192.168.1.23:8765  PIN 4711`.
3. On the Mac run `~/a7iii-mods/sync-photos.sh` and type the PIN. Everything new goes to `Pictures/A7III`, one folder per day, and every file is checked. Leave it open and each new photo follows by itself. If the connection breaks, it goes on where it stopped.
4. Or type the address into any browser, on the phone too: you see your photos and save one, several or everything new.

If the box shows `WI-FI A7III-SYNC` with a password, the camera opened its own network: join that one first. Nothing on the card is ever changed or deleted. While you film or shoot, the transfer waits.

## HDMI 4K Info: shooting info on the monitor

With a monitor on HDMI and 4K recorded to the card, Sony shows the shooting info and the face frame on the camera only. With this mod the info stays on the monitor.

1. MENU, Setup, HDMI Settings, **HDMI Info. Display: Off**. MENU, Setup, **4K Output Sel.: Memory Card+HDMI**. 4K at 24p.
2. Pull the HDMI cable.
3. MENU, **MODS**, **HDMI 4K Info**, **Mod Status: ON**. Leave **Face tracking** Off at first.
4. Plug the HDMI cable in. After every change in the mod, pull it and plug it in again.

Test it with a clip that does not matter: 1 minute, then 20 minutes. Only then try Face tracking On. Not together with Open Gate or Pro 422 yet.

## Encoder Modes: more data, other frame rates

More data, all-intra or 4:2:2 10-bit for the frame rates that Pro 422 Advanced leaves out, for example 4K with 150M or 300M and Full HD 25p, 50p and 100p. amjadnab tested the values on their own A7 III; this mod with them has not run on a camera.

1. MENU, File Format **XAVC S 4K** with **100M**, or **XAVC S HD** with **50M** (100p: 100M). 25p, 50p and 100p need PAL.
2. MENU, **MODS**: **Pro 422 Advanced**, **6K 24p/30p** and **Open Gate 3:2** OFF.
3. **Encoder Modes**: choose the line you want, then **Mod Status: ON**.
4. Record 20 seconds and check the clip with `~/a7iii-mods/check-clip.sh`. 150M and 200M need a V30 card, 300M a V60 card in slot 1.

## RAW video: what is possible, and a test

Real RAW video is not possible on this camera: the full RAW picture never leaves the sensor's own chip, and a card could not take 4K RAW either. What works without any mod is a **RAW burst at 10 pictures per second**, about 9 seconds long, as a real 10 fps RAW clip:

1. Dial on **M**, 1/50, a fixed ISO. File Format **RAW**, RAW File Type **Compressed**. Drive mode **Cont. Shooting: Hi+**, **Silent Shooting: On**.
2. Hold the shutter for 3 seconds. Copy the photos to a folder on the Mac.
3. In Terminal, run `~/a7iii-mods/raw-burst.sh`, a space, then drag the folder in and press Return. It writes a CinemaDNG clip for DaVinci Resolve next to the photos.

**RAW Probe** in the MODS list is a test tool. It writes a tiny RAW clip of 384 x 208 dots to the card, as proof of what can be reached. Leave it OFF unless you want to help me find out more: there is a small risk that the camera restarts.

## Three more, by AlphaPrism-dev

| Mod | What it does |
|---|---|
| Rear LCD 60fps | the rear screen shows 60 pictures per second. Its author has confirmed it on a real A7 III. Switch it OFF before Open Gate goes ON; afterwards it may go on again |
| S-Log3 Ext | more room at the top of S-Log3. Its author has confirmed it on a real A7 III. Not together with Arri Curves or Film Sims 3D |
| Silent Unlock | Picture Profile, Picture Effect, Auto HDR, multi-frame noise reduction and flash also with Silent Shooting. Choose the setting first, then switch Silent Shooting on: the menu line may stay grey |

## What not to use together

- **Recording mods:** one at a time. 6K goes neither with Open Gate nor with Pro 422 Advanced; Open Gate does not go with Face Track 120p. Open Gate with Pro 422 Advanced works in 4K 24p 100M only: try each alone first.
- **Colour mods:** Film Sims 3D, Recipe Lab and Arri Curves one at a time. S-Log3 Ext not with Arri Curves and not with Film Sims 3D.
- **Shutter mods:** Shot Lab, Multi Shot and Pre-Capture one at a time. The box says which one to switch off.
- **Focus Lab** waits while Shot Lab moves the lens.
- **Encoder Modes** and **HDMI 4K Info** alone at first.

## When something goes wrong

| What you see | Do this |
|---|---|
| The screen is frozen or the menu does not open after loading | wait one minute, then the battery-out reset. The camera is as before |
| The camera restarted | the mods may be gone. Run `load-mod.sh logs`, then the battery-out reset. Tell me which mod you had just switched |
| A mod says ERR | it refused. Press once to clear ERR, switch the other mod off, press again. If it stays: battery-out reset |
| A recording mod says ON, but the clip is normal | it refused without saying so (6K, Pro 422, Open Gate, Face Track). Another one is ON, or the Record Setting is wrong |
| Black strip at the bottom in Open Gate | press Playback once, half-press, record again |
| After Pro 422 HD 60p or 6K, the picture looks wrong | mod OFF, power switch OFF, 5 seconds, ON |
| 4:2:2 clips glitch in the camera's own playback | normal. They are fine on the Mac |

## Finish the photos on the Mac

1. Copy the photos to the Mac.
2. In Terminal, type `~/a7iii-mods/stack-photos.sh` and a space, drag the folder in, press Return.
3. It finds the series by itself and asks when it is not sure. Results go into a new folder `stacked`. Your photos are never changed.

You can name the mode yourself, for example `~/a7iii-mods/stack-photos.sh nd` and then the photos.

| Mode | Makes |
|---|---|
| hdr, focus, hdrstack | the sets from Shot Lab |
| nd | smooth water in daylight, from 16 to 64 photos |
| trails | star trails |
| highres | a larger, finer photo from 8 to 16 hand-held ones |
| clean | less noise |
| light | light painting, car lights, fireworks |
| gnd | a darker sky over the land |
| double | multiple exposure |
| best | a copy of the sharpest photos of a burst or a Pre-Capture folder |
| motion | one subject several times in one photo, tripod only |
| timelapse | a video without flicker for DaVinci Resolve |
| vanish | the empty place: people and cars that moved are gone |
| pano | one panorama from 2 to 12 photos |

## Who made the mods

| Maker | What |
|---|---|
| abetllacer | the original pack for the A7 III, with Pro 422 Advanced, Cinema HUD, False Color, Face Track 120p and 6K 24p/30p |
| nolan2628 | Film Sims 3D |
| voxivoid | Recipe Lab |
| ivica00 and AlphaPrism-dev | the MODS tab, the loader, Arri Curves, Full Touch Menu and Mods Tab Look |
| azarcoya97 and ivica00 | research and tests for Open Gate 3:2 |
| AlphaPrism-dev | Rear LCD 60fps, S-Log3 Ext and Silent Unlock |
| klauckter | the idea behind HDMI 4K Info |
| amjadnab | the tested values in Encoder Modes |
| yanispap | why the red frame of Cinema HUD stayed on, and the repair |
| ma1co and others | Sony-PMCA-RE, the USB connection to the camera |

The other mods and both apps are ours. If you give the files to someone, these names and the source code (folder `src` in the pack) go along with them: that is what the licence, GPL-3.0, asks for.
