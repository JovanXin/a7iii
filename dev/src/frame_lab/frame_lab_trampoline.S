.syntax unified
.thumb
.section .text

/* Frame Lab, ILCE-7M3 FW 4.04: the addresses the mod uses, enum in frame_lab.c. Written for the reference bases of
 * reference_layout_ilce7m3.txt (libObj.so 0x062c0000, viewUnified2.so 0x1436c000); the loader (RLC1) moves every .word
 * to where the library is. */
.balign 4
.global fl_api
.hidden fl_api
fl_api:
    /* libObj.so */
    .word 0x068a1079    /* GraphicsEngine::getInstance() */
    .word 0x068a1427    /* GraphicsEngine::postRender() (checked, never called) */
    .word 0x068cdfb1    /* current canvas */
    .word 0x068d1fb5    /* set scissor(x, y, w, h) */
    .word 0x068d20e9    /* begin scene(clear colour or 0) */
    .word 0x068d211f    /* end scene() */
    .word 0x06ad2345    /* GraphicsContext3DOGL::fillRect(colour, rectangle) */
    .word 0x06ad2475    /* GraphicsContext3DOGL: set render state(number, value) */
    .word 0x06ad1b25    /* GraphicsContext3DOGL: get render state(number) */
    .word 0x06ad16d5    /* GraphicsContext3DOGL: choose the matrix stack */
    .word 0x06ad16df    /* GraphicsContext3DOGL: which matrix stack */
    .word 0x06ad264d    /* GraphicsContext3DOGL: push matrix */
    .word 0x06ad2633    /* GraphicsContext3DOGL: pop matrix */
    .word 0x06ad25ff    /* GraphicsContext3DOGL: load matrix(16 floats) */
    .word 0x068d4ca9    /* "is a full repaint wanted" (checked, never called) */
    .word 0x068d4cc1    /* "one full repaint done" (checked, never called) */
    .word 0x06b229dd    /* Event::Event(id, type, destination) */
    .word 0x06b23f89    /* EventManager::push(Event*, bool) */
    .word 0x06b2aa2f    /* the model manager's record of model n */
    .word 0x063c0a54    /* operator new */
    .word 0x063c430c    /* pthread_create */
    .word 0x063c1d7c    /* pthread_detach */
    /* viewUnified2.so */
    .word 0x144c9230    /* ParamList::ParamList(0) */
    .word 0x144c8b30    /* ParamList::~ParamList() */
    .word 0x144c9ff0    /* getModelInfo(model name, information, list, 0) */
    .word 0x144cd815    /* find an int in the list: the value is at +0x10 */
    .word 0x1475626d    /* CmnViewFocus::getOutputType(int *shape): which screen, which picture shape */
    .word 0x14659db3    /* WrapperSettingUtil::isMovieRecording() */
    .word 0x1465e1ed    /* CmnViewModelWrpCameraZoom::getMagnificationRate() */
    /* data */
    .word 0x07513398    /* class table of the canvas, GraphicsContext3DMusashi: read in the running 4.04 firmware. It inherits
                         * from GraphicsContext3DOGL (0x07513650) and keeps all the functions used here */
    .word 0x075033f8    /* class table of ModelCamera */
    .word 0x075b0204    /* where the model manager is found: its object, +0x18 */
    .word 0x075b3430    /* full repaints still to do, one byte */
    .word 0x075e88b8    /* EventManager* */
    .word 0x14df1dd4    /* CmnForUseMultipleViewStatus: the status word */

/* Ends the "$d" region so that the packer relocates every word above. */
.balign 4
.global fl_tramp_end
.hidden fl_tramp_end
.thumb_func
fl_tramp_end:
    bx lr
    .balign 4

.section .note.GNU-stack,"",%progbits
