.syntax unified
.thumb
.section .text

/* SMOD v2 lifecycle entries: r0 = on, r4 = the loader's record of this mod (mod_common/mod_shown.h, mod_off_kept.h). */
.balign 4
.global is_life
.thumb_func
is_life:
    mov r1, r4
    b.w is_on

.balign 4
.global is_life_off
.thumb_func
is_life_off:
    mov r1, r4
    b.w is_off

/* Multi Shot, ILCE-7M3 FW 4.04. Library addresses are written for the reference bases of reference_layout_ilce7m3.txt
 * (libObj.so 0x062c0000, viewUnified2.so 0x1436c000); the loader (RLC1) moves every .word to where the library is. */

/* Both hooks sit at the top of a function f(message, command buffer, running number) of Sony's camera object, which fills in
 * a command for the camera processor and answers 0 if that worked. No stack arguments. The loader's jump goes straight to
 * is_cap_hook / is_iso_hook in incam_stack.c, which call Sony's function through these two: the 12 bytes that the jump
 * covers, then on behind them. None of the instructions depends on where it stands.
 *
 * SetCapModeForLiro, libObj +0xace064 (bytes checked in the 4.04 file):
 *   2d e9 f0 4f  push.w {r4-r11, lr}
 *   9d b0        sub    sp, #0x74
 *   00 af        add    r7, sp, #0
 *   83 46        mov    r11, r0
 *   0c 46        mov    r4, r1 */
.balign 4
.global is_cap_sony
.hidden is_cap_sony
.thumb_func
is_cap_sony:
    push.w {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    sub sp, #0x74
    add r7, sp, #0
    mov r11, r0
    mov r4, r1
    ldr.w pc, is_cap_resume
.balign 4
is_cap_resume:
    .word 0x06d8e071

/* SetISOSpeedRateForLiro, libObj +0xabc694 (bytes checked in the 4.04 file):
 *   2d e9 f0 41  push.w {r4-r8, lr}
 *   00 af        add    r7, sp, #0
 *   05 46        mov    r5, r0
 *   0c 46        mov    r4, r1
 *   90 46        mov    r8, r2 */
.balign 4
.global is_iso_sony
.hidden is_iso_sony
.thumb_func
is_iso_sony:
    push.w {r4, r5, r6, r7, r8, lr}
    add r7, sp, #0
    mov r5, r0
    mov r4, r1
    mov r8, r2
    ldr.w pc, is_iso_resume
.balign 4
is_iso_resume:
    .word 0x06d7c6a1

/* libObj.so (the last one: viewUnified2.so): enum A_* in incam_stack.c, same order. */
.balign 4
.global is_api
.hidden is_api
is_api:
    .word 0x06ce4b21    /* Sony's store of camera settings ("CamSetParams") */
    .word 0x06cf9365    /* read one of them (store, number, out): 0 = it is there */
    .word 0x0666c55f    /* object handle by number (8 = camera) */
    .word 0x063c303c    /* MWF::ObjMsg(uint, uint) */
    .word 0x063c2838    /* ~ObjMsg() */
    .word 0x063c4e18    /* ObjMsg::AddParam(uint, const Param&) */
    .word 0x063c598c    /* ObjMsg::GetParam(uint): 0 or a parameter, its value is the first word */
    .word 0x063c2fe0    /* ObjMsg::SetCommonRelayParam(uint, const Param&) */
    .word 0x063c3b94    /* ParamStd<int>(int) */
    .word 0x063c2190    /* ~ParamStd<int>() */
    .word 0x063c6454    /* ParamStd<uint>(uint) */
    .word 0x063c0aec    /* ~ParamStd<uint>() */
    .word 0x063c0a98    /* ObjIf::IssueCommandAsync(void*, ObjMsg*) */
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */
    .word 0x06b229dd    /* Event::Event(ulong id, uchar type, uchar dest) */
    .word 0x06b23f89    /* EventManager::push(Event*, bool) */
    .word 0x063c0a54    /* operator new */
    .word 0x068a1079    /* GraphicsEngine::getInstance() */
    .word 0x068a1427    /* GraphicsEngine::postRender() (checked, never called) */
    .word 0x068cdfb1    /* current canvas */
    .word 0x068d1fb5    /* set scissor */
    .word 0x068d20e9    /* begin scene */
    .word 0x068d211f    /* end scene */
    .word 0x06ad2345    /* GraphicsContext3DOGL::fillRect */
    .word 0x068d4ca9    /* "is a full repaint wanted" (checked, never called) */
    .word 0x068d4cc1    /* "one full repaint done" (checked, never called) */
    .word 0x06b2aa2f    /* record of a UI model by number (11 = camera) */
    .word 0x0670cb19    /* stores the reported shutter speed in the camera model (checked, never called) */
    /* from here on data, not functions */
    .word 0x075b3430    /* the counter both repaint functions use, one byte */
    .word 0x075e88b8    /* EventManager* */
    .word 0x075b0204    /* all UI models */
    .word 0x075033f8    /* class of the camera model */
    .word 0x14df1dd4    /* viewUnified2.so: Sony's word about what is on the screen */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global is_tramp_end
.hidden is_tramp_end
.thumb_func
is_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
