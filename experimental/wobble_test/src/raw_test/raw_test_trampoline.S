.syntax unified
.thumb
.section .text

/* SMOD v2 lifecycle entry (--on): r0 = on, r4 = the loader's record of this mod (mod_common/mod_shown.h). */
.balign 4
.global rt_life
.thumb_func
rt_life:
    mov r1, r4
    b.w rt_on

/* RAW Test, ILCE-7M3 FW 4.04. No hooks: only addresses of Sony's own functions, written for the reference bases of
 * reference_layout_ilce7m3.txt (libObj.so 0x062c0000, libInfraFsys.so 0x04c50000, viewUnified2.so 0x1436c000); the loader (RLC1) moves every .word to
 * where the library is. libObj.so: enum A_* in raw_test.c, same order. */
.balign 4
.global rt_api
.hidden rt_api
rt_api:
    .word 0x063c0a54    /* operator new */
    .word 0x06b229dd    /* Event::Event(ulong id, uchar type, uchar dest) */
    .word 0x06b23f89    /* EventManager::push(Event*, bool) */
    .word 0x075e88b8    /* EventManager* slot */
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
    .word 0x063c58fc    /* Fsys_Open(path, handle*, mode): 0 = done. mode 1 read, 7 read + write + create */
    .word 0x063c325c    /* Fsys_Write(handle, from, bytes): bytes written, below 0 = error */
    .word 0x063c3f58    /* Fsys_Close(handle): 0 = done */
    .word 0x063c1df8    /* Fsys_GetDriveLetter(device): 'A'..'Z' */
    .word 0x063c2ee8    /* Fsys_Remove(path): 0 = done */
    .word 0x063c6244    /* mcmn_dmm_alloc(unit, 0, handle*): 0 = reserved */
    .word 0x063c5068    /* mcmn_dmm_getextent(handle, 0, {address, bytes}*) */
    .word 0x063c0ac8    /* mcmn_dmm_free(handle) */
    .word 0x063c1624    /* Fsys_Flush(handle): writes out what the file system still keeps in memory, the directory too: 0 = done */

/* libInfraFsys.so */
.balign 4
.global rt_fs_api
.hidden rt_fs_api
rt_fs_api:
    .word 0x04c6cd2d    /* Fsys_WriteDirectFile(path, time*, bytes, {address, bytes}*, pieces): 0 = done */

/* viewUnified2.so */
.balign 4
.global rt_vu_api
.hidden rt_vu_api
rt_vu_api:
    .word 0x14659db3    /* WrapperSettingUtil::isMovieRecording(ViewBaseProduct*) */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global rt_tramp_end
.hidden rt_tramp_end
.thumb_func
rt_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
