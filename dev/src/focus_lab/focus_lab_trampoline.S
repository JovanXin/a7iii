.syntax unified
.thumb
.section .text

/* Focus Lab, ILCE-7M3 FW 4.04. Library addresses are written for the reference bases of reference_layout_ilce7m3.txt
 * (libObj.so 0x062c0000, viewUnified2.so 0x1436c000); the loader (RLC1) moves every .word to where the library is.
 * No hooks: this mod changes no Sony code. */

/* libObj.so: enum A_* in focus_lab.c, same order. */
.balign 4
.global fl_api
.hidden fl_api
fl_api:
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
    .word 0x06b44341    /* inside InfraInput::GetEventStatus: how it looks a button up (checked, never called) */
    .word 0x075e8d04    /* InfraInput* slot */

/* viewUnified2.so: enum V_* in focus_lab.c. */
.balign 4
.global fl_vu_api
.hidden fl_vu_api
fl_vu_api:
    .word 0x144c9230    /* list of values(0) */
    .word 0x144c8b30    /* ~list of values() */
    .word 0x144c9ff0    /* getModelInfo(model name, information, list, 0) */
    .word 0x144cd815    /* find an int in the list: the value is at +0x10 */
    .word 0x144cd755    /* find a bool in the list: the value is at +0x10 */
    .word 0x146273b9    /* checkAPSC(): 1 = the picture is cropped to APS-C / Super 35 */
    .word 0x1465efcd    /* CmnForUseMultipleViewStatus::getMenuExistenceStatus() (checked: it uses the next slot) */
    .word 0x14c54c88    /* pointer to Sony's view status word */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global fl_tramp_end
.hidden fl_tramp_end
.thumb_func
fl_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
