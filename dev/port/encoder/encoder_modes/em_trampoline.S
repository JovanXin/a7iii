/* SPDX-License-Identifier: GPL-3.0-only. After p4a_trampoline.S of Pro 422 Advanced by abetllacer (names changed). */
.syntax unified
.thumb
.section .text
/* viewUnified2.so 4.04 (ref base 0x1436c000), relocated by RLC1:
 *   +0x2eddb3 Thumb WrapperSettingUtil::isMovieRecording (see docs/CINEMA_UPDATE_RESEARCH.md §1) */
.balign 4
.global em_vu_api
.hidden em_vu_api
em_vu_api:
    .word 0x14659db3
.balign 4
.global em_trampoline_end
.hidden em_trampoline_end
.thumb_func
em_trampoline_end:
    bx lr
    .balign 4
.section .note.GNU-stack,"",%progbits
