.syntax unified
.thumb
.section .text

/* HDMI 4K Info, ILCE-7M3 FW 4.04. SPDX-License-Identifier: GPL-3.0-only
 * Reference places (reference_layout_ilce7m3.txt): viewUnified2.so 0x1436c000, libObj.so 0x062c0000; the loader (RLC1) moves every .word.
 *
 * viewUnified2.so +0x2d2b7c, 12 bytes:            r4 = the display control, r8 = the caller's flag (always 0 in 4.04)
 *   b8 f1 00 0f  cmp.w r8, #0
 *   02 d1        bne   +0x2d2b88
 *   20 46        mov   r0, r4
 *   fe f7 42 ff  bl    info layer on HDMI = 0
 * then +0x2d2b88: mov r0, r4 / bl face frame = 3, and +0x2d2b8e: the end of the function */
.balign 4
.global h4_view
.hidden h4_view
.thumb_func
h4_view:
    cmp.w r8, #0
    bne 3f
    push {r4, lr}
    bl h4_view_want
    pop {r4, lr}
    cbz r0, 2f
    push {r0, lr}
    mov r0, r4
    ldr r3, h4_info_on
    blx r3
    pop {r0, lr}
    lsls r0, r0, #30            /* bit 1: the face frame too */
    bpl 3f
    push {r4, lr}
    mov r0, r4
    ldr r3, h4_face_all
    blx r3
    pop {r4, lr}
    ldr.w pc, h4_view_end
2:  push {r4, lr}
    mov r0, r4
    ldr r3, h4_info_off
    blx r3
    pop {r4, lr}
3:  ldr.w pc, h4_view_back

/* libObj.so +0xb49448, 12 bytes:                  r1 = 0x23da, r2 = the value asked for, r3 = the setting that would be forced
 *   8a 42        cmp   r2, r1
 *   73 f0 f7 a8  bne.w +0xc3c63c
 *   4c f2 a1 02  movw  r2, #0xc0a1
 *   93 42        cmp   r3, r2
 * then +0xb49454: bne.w +0xc3c642 on these flags. +0xc3c63c = "this rule does not count" */
.global h4_rule
.hidden h4_rule
.thumb_func
h4_rule:
    cmp r2, r1
    bne 4f
    movw r2, #0xc0a1
    cmp r3, r2
    bne 5f                      /* any other setting: Sony's own way, on these flags */
    push {r0-r3, r12, lr}
    bl h4_rule_lift
    cmp r0, #0
    pop {r0-r3, r12, lr}
    beq 6f
    mov r2, r1
    b 4f
6:  cmp r3, r2
5:  ldr.w pc, h4_rule_back
4:  ldr.w pc, h4_rule_none

.balign 4
.global h4_view_back
.hidden h4_view_back
h4_view_back: .word 0x1463eb89     /* viewUnified2 +0x2d2b88 */
h4_view_end:  .word 0x1463eb8f     /* +0x2d2b8e */
h4_info_on:   .word 0x1463d96d     /* +0x2d196c: model/DISPLAY 0x12006010 = 1 */
h4_info_off:  .word 0x1463da0d     /* +0x2d1a0c: = 0 */
h4_face_all:  .word 0x1463da5d     /* +0x2d1a5c: face frame 7 = panel, EVF, HDMI */
.global h4_rule_back
.hidden h4_rule_back
h4_rule_back: .word 0x06e09455     /* libObj +0xb49454 */
h4_rule_none: .word 0x06efc63d     /* libObj +0xc3c63c */
.global h4_api
.hidden h4_api
h4_api:
    .word 0x063c1fc4               /* libObj +0x101fc4, ARM: BackupManager::Bkup_Read(int, void *) */
    .word 0x14722a05               /* viewUnified2 +0x3b6a04: CmnViewBigModelUtil::getInstance() */
    .word 0x14726ce5               /* +0x3bace4: isNot4kMode() */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global h4_tramp_end
.hidden h4_tramp_end
.thumb_func
h4_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
