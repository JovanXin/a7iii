.syntax unified
.thumb
.section .text

/* Wi-Fi Sync, ILCE-7M3 FW 4.04. Library addresses are written for the reference bases of reference_layout_ilce7m3.txt; the loader
 * (RLC1) moves every .word to where the library is: libObj.so 0x062c0000, libmpr.so 0x075ef000,
 * viewUnified2.so 0x1436c000, libInfraFsys.so 0x04c50000. */

/* SMOD v2 lifecycle entry (--on): r0 = on, r4 = the loader's record of this mod (mod_common/mod_shown.h). */
.balign 4
.global wm_life
.thumb_func
wm_life:
    mov r1, r4
    b.w wm_on

/* ConPutWriteStill (libmpr.so +0x857074): the camera writes a photo to a card. 12 bytes, as in the 4.04 file:
 *   2d e9 f0 41  push.w {r4-r8, lr}
 *   0d 46        mov r5, r1
 *   00 af        add r7, sp, #0
 *   04 46        mov r4, r0
 *   40 49        ldr r1, [pc, #0x100]     the word at 0x07e46180 */
.balign 4
.global wm_hook_write
.hidden wm_hook_write
.thumb_func
wm_hook_write:
    push {r0-r3, r12, lr}
    bl wm_wrote
    pop {r0-r3, r12, lr}
    push.w {r4-r8, lr}
    mov r5, r1
    add r7, sp, #0
    mov r4, r0
    ldr r1, wm_write_word
    ldr r1, [r1]
    ldr.w pc, wm_write_back
.balign 4
wm_write_word:
    .word 0x07e46180
wm_write_back:
    .word 0x07e46081

/* int wm_clone(void *stack_end, void (*child)(void *), void *arg): a new process that shares the memory until it runs another
 * program (clone with CLONE_VM | CLONE_VFORK | SIGCHLD); this thread waits so long. -> its number, or a negative error */
.balign 4
.global wm_clone
.hidden wm_clone
.thumb_func
wm_clone:
    push {r4-r7, lr}
    mov r5, r1
    mov r6, r2
    mov r1, r0
    movw r0, #0x4111
    movs r2, #0
    movs r3, #0
    movs r4, #0
    movs r7, #120
    svc #0
    cbz r0, 1f
    pop {r4-r7, pc}
1:  mov r0, r6
    blx r5
    movs r0, #127
    movs r7, #1
    svc #0
    b 1b

/* The compiler calls these by itself. */
.global memset
.hidden memset
.thumb_func
memset:
    mov r3, r0
    add r2, r3
1:  cmp r3, r2
    it eq
    bxeq lr
    strb r1, [r3], #1
    b 1b
.global memcpy
.hidden memcpy
.thumb_func
memcpy:
    push {r0, lr}
    add r2, r1
1:  cmp r1, r2
    it eq
    popeq {r0, pc}
    ldrb r3, [r1], #1
    strb r3, [r0], #1
    b 1b

.balign 4
.global wm_api
.hidden wm_api
wm_api:                 /* enum A_* in wifi_sync.c, same order; functions first */
    .word 0x06b229dd    /* Event::Event(ulong id, uchar type, uchar dest) */
    .word 0x06b23f89    /* EventManager::push(Event*, bool) */
    .word 0x063c0a54    /* operator new */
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
    .word 0x063d4445    /* InputService::reloadTimer_MSS_UI(): winds up the sleep timer */
    .word 0x063c58f0    /* Backup_read(id, buffer): Sony's settings, only read */
    .word 0x1474951d    /* captureStatus: 0 = no photo is being taken */
    .word 0x04c6bfe5    /* Fsys_Open(path, &handle, 1): 0 = ok */
    .word 0x04c685e9    /* Fsys_Read(handle, buffer, length): bytes */
    .word 0x04c683e9    /* Fsys_Close(handle) */
    .word 0x04c68eed    /* Fsys_Seek(handle, -, 64-bit place, from where, 64-bit answer or 0): 0 = ok */
    .word 0x04c694d9    /* Fsys_FindFirst(pattern, 0x80, buffer): 0 = found, 2 = nothing (more) */
    .word 0x04c69695    /* Fsys_FindNext(buffer) */
    .word 0x04c67dd1    /* Fsys_GetMountDrives(): bit 0 = drive A */
    .word 0x075e88b8    /* EventManager* */
    .word 0x075b3430    /* the counter of wanted full repaints, one byte */
    .word 0x14df1dd4    /* Sony's status word: what lies over the live view (CmnForUseMultipleViewStatus) */
    .word 0x04cf99b8    /* Fsys: 26 pointers to the records of the drives; +0x954 = name of the device */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global wm_tramp_end
.hidden wm_tramp_end
.thumb_func
wm_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
