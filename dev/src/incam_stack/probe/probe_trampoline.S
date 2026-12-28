.syntax unified
.thumb
.section .text
.balign 4
.global pb_api
.hidden pb_api
pb_api:
    .word 0x0666c55f    /* object handle by number (8 = camera) */
    .word 0x063c303c    /* MWF::ObjMsg(uint, uint) */
    .word 0x063c2fd4    /* MWF::ObjMsg() */
    .word 0x063c2838    /* ~ObjMsg() */
    .word 0x063c4e18    /* ObjMsg::AddParam */
    .word 0x063c2fe0    /* ObjMsg::SetCommonRelayParam */
    .word 0x063c3b94    /* ParamStd<int>(int) */
    .word 0x063c2190
    .word 0x063c6454    /* ParamStd<uint>(uint) */
    .word 0x063c0aec
    .word 0x063c3ff0    /* ParamStd<bool>(bool) */
    .word 0x063c7360
    .word 0x063c3764    /* ObjIf::IssueCommandSync */
    .word 0x063c0a98    /* ObjIf::IssueCommandAsync */
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */
    .word 0x063c5e8c    /* InhInfo::GetInhInfo */
    .word 0x063c598c    /* ObjMsg::GetParam(uint) */
    .word 0x063c3194    /* ObjMsg::GetParam(uint, type) */
    .word 0x063c2804    /* ParamStd<bool>::GetValue() */
    .word 0x063c3c90    /* ParamArray<uint>::GetValue() */
    .word 0x062c0000    /* libObj.so */
    .word 0x1436c000    /* viewUnified2.so */
    .word 0x063c6104    /* ObjMsg::AddParam(uint, const Param*) */
    .word 0x063c6408    /* ParamStd<signed char>(signed char) */
    .word 0x063c1494
.balign 4
.global pb_end
.hidden pb_end
.thumb_func
pb_end:
    bx lr
    .balign 4
.section .note.GNU-stack,"",%progbits
