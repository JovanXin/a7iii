    0x52d62887u,   /* Event::Event(ulong id, uchar type, uchar dest) */
    0x44c16fd0u,   /* EventManager::push(Event*, bool) */
    0x326ca124u,   /* operator new */
    0x108546b9u,   /* pthread_create */
    0x3c513386u,   /* pthread_detach */
    0xe080d7f8u,   /* GraphicsEngine::getInstance() */
    0x970278e9u,   /* GraphicsEngine::postRender() (checked, never called) */
    0x4f287385u,   /* current canvas */
    0x57e8036du,   /* set scissor */
    0x247daac2u,   /* begin scene */
    0x97246328u,   /* end scene */
    0xf357c9d4u,   /* GraphicsContext3DOGL::fillRect */
    0x7b595e71u,   /* "is a full repaint wanted" (checked, never called) */
    0x6d28eb3bu,   /* "one full repaint done" (checked, never called) */
    0x4859faf3u,   /* InputService::reloadTimer_MSS_UI(): winds up the sleep timer */
    0xa1ed6fafu,   /* Backup_read(id, buffer): Sony's settings, only read */
    0xb1e90a5eu,   /* captureStatus: 0 = no photo is being taken */
    0xa4dd0270u,   /* Fsys_Open(path, &handle, 1): 0 = ok */
    0xa0a0ea17u,   /* Fsys_Read(handle, buffer, length): bytes */
    0x9e5a40d3u,   /* Fsys_Close(handle) */
    0x3571e5e4u,   /* Fsys_Seek(handle, -, 64-bit place, from where, 64-bit answer or 0): 0 = ok */
    0x625099f1u,   /* Fsys_FindFirst(pattern, 0x80, buffer): 0 = found, 2 = nothing (more) */
    0x4e550283u,   /* Fsys_FindNext(buffer) */
    0xc02b2c9au,   /* Fsys_GetMountDrives(): bit 0 = drive A */
