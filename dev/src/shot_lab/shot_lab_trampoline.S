.syntax unified
.thumb
.section .text

/* SMOD v2 lifecycle entry (--on): r0 = on, r4 = the loader's record of this mod (mod_common/mod_shown.h). */
.balign 4
.global sl_life
.thumb_func
sl_life:
    mov r1, r4
    b.w sl_on

/* Shot Lab, ILCE-7M3 FW 4.04. Library addresses are written for the reference bases of reference_layout_ilce7m3.txt
 * (libObj.so 0x062c0000, viewUnified2.so 0x1436c000); the loader (RLC1) moves every .word to where the library is. */

/* Hook inside EventManager::push(Event*, bool), libObj +0x863fac, 12 bytes (checked in the 4.04 file):
 *   22 68        ldr   r2, [r4]
 *   a3 68        ldr   r3, [r4, #8]
 *   29 46        mov   r1, r5
 *   52 f8 28 00  ldr.w r0, [r2, r8, lsl #2]
 *   98 47        blx   r3
 * r4 = EventManager, r5 = the event (id at +4). Every event passes here once, with the queue lock held. */
.balign 4
.global sl_push_hook
.hidden sl_push_hook
.thumb_func
sl_push_hook:
    push {r0-r3, r12, lr}
    mov r0, r5
    bl sl_on_event
    pop {r0-r3, r12, lr}
    ldr r2, [r4]
    ldr r3, [r4, #8]
    mov r1, r5
    ldr.w r0, [r2, r8, lsl #2]
    blx r3
    ldr.w pc, sl_push_resume
.balign 4
sl_push_resume:
    .word 0x06b23fb9

/* Hook at the top of WriteStillComp, libObj +0x8cb0f8, 12 bytes (checked in the 4.04 file):
 *   2d e9 f0 4f  push.w {r4-r11, lr}
 *   0d 46        mov    r5, r1
 *   f5 49        ldr    r1, [pc, #0x3d4]     = 0x0065598c (relative to the pc of the instruction we return to)
 *   8f b0        sub    sp, #0x3c
 *   04 46        mov    r4, r0 */
.balign 4
.global sl_save_hook
.hidden sl_save_hook
.thumb_func
sl_save_hook:
    push {r0-r3, r12, lr}
    bl sl_on_saved
    pop {r0-r3, r12, lr}
    push.w {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    mov r5, r1
    ldr.w r1, sl_save_word
    sub sp, #0x3c
    mov r4, r0
    ldr.w pc, sl_save_resume
.balign 4
sl_save_resume:
    .word 0x06b8b105
sl_save_word:
    .word 0x0065598c        /* the literal at libObj +0x8cb4d4; Sony's next instruction adds pc to it */

/* Hook at the top of pvt_SetSpinalReflex(this, on), libObj +0x711078, 12 bytes (checked in the 4.04 file):
 *   b0 b5        push  {r4, r5, r7, lr}
 *   00 af        add   r7, sp, #0
 *   05 46        mov   r5, r0
 *   0c 46        mov   r4, r1
 *   0e f0 42 f9  bl    0x71f308               pvt_CheckSetSpinalReflex: may it be switched on? 0 = the caller does nothing
 * While the mod takes pictures the answer is no. */
.balign 4
.global sl_rule_hook
.hidden sl_rule_hook
.thumb_func
sl_rule_hook:
    push {r0-r3, r12, lr}
    mov r0, r1
    bl sl_keeps_wire_off
    cmp r0, #0
    pop {r0-r3, r12, lr}
    bne 1f
    push {r4, r5, r7, lr}
    add r7, sp, #0
    mov r5, r0
    mov r4, r1
    ldr.w r12, sl_rule_check
    blx r12
    ldr.w pc, sl_rule_resume
1:  movs r0, #0
    bx lr
.balign 4
sl_rule_check:
    .word 0x069df309
sl_rule_resume:
    .word 0x069d1085

/* libObj.so: enum A_* in shot_lab.c, same order. */
.balign 4
.global sl_api
.hidden sl_api
sl_api:
    .word 0x06b229dd    /* Event::Event(ulong id, uchar type, uchar dest) */
    .word 0x06b23f89    /* EventManager::push(Event*, bool) */
    .word 0x075e88b8    /* EventManager* slot */
    .word 0x063c0a54    /* operator new */
    .word 0x0666c55f    /* object handle by number (8 = camera) */
    .word 0x063c303c    /* MWF::ObjMsg(uint, uint) */
    .word 0x063c2fd4    /* MWF::ObjMsg() */
    .word 0x063c2838    /* ~ObjMsg() */
    .word 0x063c4e18    /* ObjMsg::AddParam(uint, const Param&) */
    .word 0x063c2fe0    /* ObjMsg::SetCommonRelayParam(uint, const Param&) */
    .word 0x063c3b94    /* ParamStd<int>(int) */
    .word 0x063c2190    /* ~ParamStd<int>() */
    .word 0x063c6454    /* ParamStd<uint>(uint) */
    .word 0x063c0aec    /* ~ParamStd<uint>() */
    .word 0x063c3764    /* ObjIf::IssueCommandSync(void*, ObjMsg*, ObjMsg*) */
    .word 0x063c0a98    /* ObjIf::IssueCommandAsync(void*, ObjMsg*) */
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */
    .word 0x068a1079    /* GraphicsEngine::getInstance() */
    .word 0x068a1427    /* GraphicsEngine::postRender() (checked, never called) */
    .word 0x068cdfb1    /* current canvas */
    .word 0x068d1fb5    /* set scissor */
    .word 0x068d20e9    /* begin scene */
    .word 0x068d211f    /* end scene */
    .word 0x06ad2345    /* GraphicsContext3DOGL::fillRect */
    .word 0x068d4ca9    /* "is a full repaint wanted" (checked, never called) */
    .word 0x068d4cc1    /* "one full repaint done" (checked, never called) */
    .word 0x075b3430    /* the counter both of them use, one byte */
    .word 0x063c5e8c    /* InhInfo::GetInhInfo(feature, ObjMsg*, 1): what switches a feature off */
    .word 0x063c598c    /* ObjMsg::GetParam(uint) */
    .word 0x063c3194    /* ObjMsg::GetParam(uint, type) */
    .word 0x063c2804    /* ParamStd<bool>::GetValue() */
    .word 0x063c3c90    /* ParamArray<uint>::GetValue() */
    .word 0x063d4445    /* InputService::reloadTimer_MSS_UI(): winds up the sleep timer */
    .word 0x063c3ff0    /* ParamStd<bool>(bool) */
    .word 0x063c7360    /* ~ParamStd<bool>() */
    .word 0x06cbc92d    /* Sony's camera object: what the core has confirmed */
    .word 0x063c6408    /* ParamStd<signed char>(signed char) */
    .word 0x063c1494    /* ~ParamStd<signed char>() */

/* viewUnified2.so: enum V_* in shot_lab.c. */
.balign 4
.global sl_vu_api
.hidden sl_vu_api
sl_vu_api:
    .word 0x1474c9a5    /* CmnViewModelWrpCameraFocus::getFocusMode()          1 = MF, 2 = AF */
    .word 0x1474cced    /* CmnViewModelWrpCameraFocus::getFocusModeSetValue()  what the user chose */
    .word 0x1474cab1    /* CmnViewModelWrpCameraFocus::getAutoFocusSetVal()    kind of AF, 1..8 */
    .word 0x144c9230    /* list of values(0) */
    .word 0x144c8b30    /* ~list of values() */
    .word 0x144c9ff0    /* getModelInfo(model name, information, list, 0) */
    .word 0x144cd815    /* find an int in the list: the value is at +0x10 */
    .word 0x14638fed    /* CmnViewModelWrpCameraExposureBias: send (switch, step, value); nothing is stored */
    .word 0x1461845d    /* CmnViewModelWrpCameraAel::setAel(0 = lock, 1 = off) */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global sl_tramp_end
.hidden sl_tramp_end
.thumb_func
sl_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
