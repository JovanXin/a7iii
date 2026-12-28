# Ideas for more mods (26 Dec 2026, 21:45), asked for by the owner: "what other possible cool mods can you think of?!"
Nothing here is built. Evidence = reading Sony's software and our own mods, unless a line says "ran".

| # | Idea | Pieces we have | Open |
|---|---|---|---|
| 1 | Marker Button: press while filming, markers in Resolve | button events arrive while recording (ran in the virtual camera: False Color); Motion Log writes a file per clip (ran) | which clock to use; Mac tool writes an EDL (Resolve: Timelines, Import, Timeline Markers from EDL) |
| 2 | Best Exposure (ETTR) and Smart HDR: as many exposures as the scene needs | Expo Lab's histogram (HI / LO / ROOM), Shot Lab's shutter steps 0x6504, exposure lock 0x39 (ran) | Expo Lab's numbers with real light |
| 3 | Day-to-night time-lapse | feasibility.md block 9; Mac tool takes out flicker | the same; steps while Sony's interval shooting runs |
| 4 | REC Guard: warns of wrong settings before a recording | getters in block B; MSGID_AUDIO_LEVEL_EVT / PARAMID_AUDIO_LEVEL exist (names seen in viewUnified2 / libObj 26 Dec) | reading the sound level |
| 5 | Film grain and halation in JPEGs | FilmPost.mod of the research repo, built for 7M3 4.04, 43,320 B, note E0833 | simulated only; licence and overlap with Film Sims 3D |
| 6 | Calm Trigger: fires when the hands are calmest, says afterwards how much the camera moved | Motion Log reads yaw, pitch, roll per picture (0x6460efb2) | do the numbers also come in photo live view; rate and scale (Motion Log's first test) |
| 7 | Turn Panorama: fires each time you have turned far enough | the same, focal length, AE lock 0x39, white balance lock 0x7658, stitching exists in A7 Monitor | the same |
| 8 | Wave to Shoot: eye sensor as shutter | events 0x15070062 / 0x15070061 (block 16) | real camera only; FINDER/MONITOR on Monitor (Manual) |
| 9 | Catch Focus (trap focus) | event 0x850c AF_LOCK_STATUS (block 14) | does it come in MF |
| 10 | Auto Zoom: even digital zoom while filming | KEY_ZOOM, KEY_UM_CONNECTOR_ZOOM_TELE / _WIDE in Sony's key table | speed, evenness |
| 11 | Phone finds the animal, camera focuses there | live picture and focus frames over Wi-Fi Sync; TOUCH_AF exists | posting a focus position, delay |
| 12 | Snake on the rear screen | overlay canvas, button hook | speed of redrawing |

My order: 1, 2, 7. Expo Lab and Motion Log on the real camera decide 2, 3, 6 and 7.
