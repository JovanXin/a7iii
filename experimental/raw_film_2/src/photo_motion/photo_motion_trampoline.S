/* SPDX-License-Identifier: GPL-3.0-only */
.syntax unified
.thumb
.section .text
/* Photo Motion, ILCE-7M3 FW 4.04. Reference bases of reference_layout_ilce7m3.txt; the loader (RLC1) moves every .word to where
 * the library is. Order of the enum in photo_motion.c; the same functions as in Motion Log. No hooks. */
.balign 4
.global pm_api
.hidden pm_api
pm_api:
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */
    .word 0x04c6bfe5    /* Fsys_Open(path, &handle, flags): 6 = write a new file; 0 = ok */
    .word 0x04c68811    /* Fsys_Write(handle, bytes, length): bytes written */
    .word 0x04c683e9    /* Fsys_Close(handle) */
    .word 0x04c69ecd    /* Fsys_Mkdir(path) */
    .word 0x04c67dd1    /* Fsys_GetMountDrives(): bit 0 = drive A */
    .word 0x04cf99b8    /* Fsys: 26 pointers to the records of the drives; +0x954 = name of the device */
.balign 4
.global pm_tramp_end
.hidden pm_tramp_end
.thumb_func
pm_tramp_end:
    bx lr
    .balign 4
.section .note.GNU-stack,"",%progbits
