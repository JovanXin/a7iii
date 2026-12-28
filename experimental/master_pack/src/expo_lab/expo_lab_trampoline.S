.syntax unified
.thumb
.section .text

/* Expo Lab, ILCE-7M3 FW 4.04. Addresses for the reference bases of reference_layout_ilce7m3.txt (libObj.so 0x062c0000,
 * viewUnified2.so 0x1436c000); the loader (RLC1) moves every .word to where the library is. Same order as the enum in
 * expo_lab.c. No hooks. */
.balign 4
.global el_api
.hidden el_api
el_api:
    .word 0x068a1079    /* GraphicsEngine::getInstance() */
    .word 0x068cdfb1    /* current canvas */
    .word 0x068d1fb5    /* set scissor */
    .word 0x068d20e9    /* begin scene */
    .word 0x068d211f    /* end scene */
    .word 0x06ad2345    /* GraphicsContext3DOGL::fillRect */
    .word 0x06b2aa2f    /* model manager: holder of a model by its id */
    .word 0x0666c55f    /* object handle by number (5 = display) */
    .word 0x063c4be4    /* IdGenerator::Get(name) */
    .word 0x063c303c    /* MWF::ObjMsg(uint, uint) */
    .word 0x063c2fd4    /* MWF::ObjMsg() */
    .word 0x063c2838    /* ~ObjMsg() */
    .word 0x063c4e18    /* ObjMsg::AddParam(uint, const Param&) */
    .word 0x063c6454    /* ParamStd<uint>(uint) */
    .word 0x063c0aec    /* ~ParamStd<uint>() */
    .word 0x063c3ff0    /* ParamStd<bool>(bool) */
    .word 0x063c7360    /* ~ParamStd<bool>() */
    .word 0x063c3764    /* ObjIf::IssueCommandSync(void*, ObjMsg*, ObjMsg*) */
    .word 0x063c598c    /* ObjMsg::GetParam(uint) */
    .word 0x063c12d0    /* ParamStd<uint>::GetValue() */
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */
    .word 0x063c58f0    /* Backup_read(id, buffer) */
    .word 0x063c3738    /* Backup_read_setting_attr(0, id, buffer): the same in Memory Recall */
    .word 0x1465ac15    /* WrapperSettingUtil::isMovieMode(0, 0) */
    .word 0x1465ab27    /* WrapperSettingUtil::isSlowAndQuickMovie(0, 0) */
    .word 0x144c9230    /* list of values(0) */
    .word 0x144c8b30    /* ~list of values() */
    .word 0x144c9ff0    /* getModelInfo(model name, information, list, 0) */
    .word 0x144cd815    /* find an int in the list: the value is at +0x10 */
    /* data */
    .word 0x075b3430    /* one byte: full repaints still wanted */
    .word 0x075e89e0    /* write end of the pipe Sony's UI loop sleeps on */
    .word 0x075e89f4    /* view manager pointer */
    .word 0x075033f8    /* class table of ModelCamera ("@M00B") */
    .word 0x075086f8    /* class table of ModelHistogram ("@M05B") */
    .word 0x14df3505    /* one byte: 1 = Memory Recall (CmnModelAndTreeId::isModeMR) */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global el_tramp_end
.hidden el_tramp_end
.thumb_func
el_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
