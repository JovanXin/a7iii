.syntax unified
.thumb
.section .text

/* SMOD v2 entry for ON: r0 = 1, r4 = the loader's record of this mod (mod_common/mod_shown.h). */
.balign 4
.global hp_life
.thumb_func
hp_life:
    mov r1, r4
    b.w hp_on

/* Two functions of Sony's libObj.so (reference base 0x062c0000); the loader moves the words to where the library is. No hooks. */
.balign 4
.global hp_api
.hidden hp_api
hp_api:
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */

/* Ends the "$d" region so that the packer relocates both words above. */
.balign 4
.global hp_end
.hidden hp_end
.thumb_func
hp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
