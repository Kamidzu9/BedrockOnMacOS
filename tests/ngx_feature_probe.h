/* Synthetic NGX -> MetalFX submission. Never uses Minecraft resources. */
static int probe_ngx_feature(ID3D12Device *device, HMODULE ngx) {
    typedef unsigned int (WINAPI *alloc_fn)(void **);
    typedef unsigned int (WINAPI *create_fn)(ID3D12GraphicsCommandList *, unsigned int, void *, void **);
    typedef unsigned int (WINAPI *evaluate_fn)(ID3D12GraphicsCommandList *, void *, void *, void *);
    typedef unsigned int (WINAPI *release_fn)(void *);
    typedef void (WINAPI *set_ui_fn)(void *, const char *, unsigned int);
    typedef void (WINAPI *set_i_fn)(void *, const char *, int);
    typedef void (WINAPI *set_f_fn)(void *, const char *, float);
    typedef void (WINAPI *set_resource_fn)(void *, const char *, ID3D12Resource *);
    alloc_fn allocate = (alloc_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_AllocateParameters");
    create_fn create = (create_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_CreateFeature");
    evaluate_fn evaluate = (evaluate_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_EvaluateFeature");
    release_fn release = (release_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_ReleaseFeature");
    release_fn destroy = (release_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_DestroyParameters");
    ID3D12CommandQueue *queue = NULL;
    ID3D12CommandAllocator *allocator = NULL;
    ID3D12GraphicsCommandList *list = NULL;
    ID3D12Fence *fence = NULL;
    ID3D12Resource *textures[4] = {0}, *upload = NULL, *readback = NULL;
    HANDLE event = NULL;
    void *params = NULL, *feature = NULL;
    int passed = 0, submitted = 0, completed = 0;
    unsigned int result;
    if (!allocate || !create || !evaluate || !release || !destroy) return 0;
#define NGXF_CHECK(call) do { HRESULT hr_ = (call); if (FAILED(hr_)) { \
    printf("NGX_FEATURE failed %s hr=0x%08lx\n", #call, (unsigned long)hr_); goto cleanup; } } while (0)
    result = allocate(&params);
    printf("NGX_FEATURE allocate=0x%08x\n", result);
    if (result != 1 || !params) goto cleanup;
    void **vtable = *(void ***)params;
    /* MSVC reverses overload order within the Set/Get virtual groups. */
    set_ui_fn set_ui = (set_ui_fn)vtable[4];
    set_i_fn set_i = (set_i_fn)vtable[3];
    set_f_fn set_f = (set_f_fn)vtable[6];
    set_resource_fn set_resource = (set_resource_fn)vtable[1];
    set_ui(params, "Width", 128); set_ui(params, "Height", 72);
    set_ui(params, "OutWidth", 256); set_ui(params, "OutHeight", 144);
    set_i(params, "PerfQualityValue", 0);
    set_i(params, "DLSS.Feature.Create.Flags", 1 | 2 | 64); /* HDR, low-resolution motion, auto exposure. */
    set_ui(params, "CreationNodeMask", 1); set_ui(params, "VisibilityNodeMask", 1);
    D3D12_COMMAND_QUEUE_DESC qdesc = {0};
    NGXF_CHECK(ID3D12Device_CreateCommandQueue(device, &qdesc, &IID_ID3D12CommandQueue, (void **)&queue));
    NGXF_CHECK(ID3D12Device_CreateCommandAllocator(device, D3D12_COMMAND_LIST_TYPE_DIRECT,
        &IID_ID3D12CommandAllocator, (void **)&allocator));
    NGXF_CHECK(ID3D12Device_CreateCommandList(device, 0, D3D12_COMMAND_LIST_TYPE_DIRECT, allocator,
        NULL, &IID_ID3D12GraphicsCommandList, (void **)&list));
    result = create(list, 1, params, &feature);
    printf("NGX_FEATURE create=0x%08x handle=%p input=128x72 output=256x144\n", result, feature);
    if (result != 1 || !feature) goto cleanup;
    D3D12_HEAP_PROPERTIES heap = {0}; heap.Type = D3D12_HEAP_TYPE_DEFAULT;
    D3D12_RESOURCE_DESC desc = {0};
    desc.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
    desc.DepthOrArraySize = 1; desc.MipLevels = 1; desc.SampleDesc.Count = 1;
    D3D12_PLACED_SUBRESOURCE_FOOTPRINT footprints[4] = {0};
    UINT64 upload_bytes = 0;
    for (unsigned int j = 0; j < 4; ++j) {
        desc.Width = j == 3 ? 256 : 128; desc.Height = j == 3 ? 144 : 72;
        desc.Format = j == 1 ? DXGI_FORMAT_R32_FLOAT : j == 2 ? DXGI_FORMAT_R16G16_FLOAT : DXGI_FORMAT_R16G16B16A16_FLOAT;
        desc.Flags = j == 3 ? D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS : D3D12_RESOURCE_FLAG_NONE;
        NGXF_CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc,
            j == 3 ? D3D12_RESOURCE_STATE_UNORDERED_ACCESS : D3D12_RESOURCE_STATE_COPY_DEST,
            NULL, &IID_ID3D12Resource, (void **)&textures[j]));
        UINT64 bytes;
        ID3D12Device_GetCopyableFootprints(device, &desc, 0, 1, 0, &footprints[j], NULL, NULL, &bytes);
        if (j != 3) { footprints[j].Offset = upload_bytes; upload_bytes += (bytes + 511) & ~511ULL; }
    }
    D3D12_RESOURCE_DESC buffer = {0};
    buffer.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER; buffer.Width = upload_bytes;
    buffer.Height = 1; buffer.DepthOrArraySize = 1; buffer.MipLevels = 1;
    buffer.SampleDesc.Count = 1; buffer.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    memset(&heap, 0, sizeof(heap)); heap.Type = D3D12_HEAP_TYPE_UPLOAD;
    NGXF_CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &buffer,
        D3D12_RESOURCE_STATE_GENERIC_READ, NULL, &IID_ID3D12Resource, (void **)&upload));
    void *mapped;
    D3D12_RANGE empty = {0};
    NGXF_CHECK(ID3D12Resource_Map(upload, 0, &empty, &mapped));
    memset(mapped, 0, (size_t)upload_bytes);
    for (unsigned int y = 0; y < 72; ++y) {
        unsigned short *color = (unsigned short *)((BYTE *)mapped + footprints[0].Offset + y * footprints[0].Footprint.RowPitch);
        float *depth = (float *)((BYTE *)mapped + footprints[1].Offset + y * footprints[1].Footprint.RowPitch);
        for (unsigned int x = 0; x < 128; ++x) {
            color[4*x] = 0x3400; color[4*x+1] = 0x3800; color[4*x+2] = 0x3a00; color[4*x+3] = 0x3c00;
            depth[x] = 0.5f;
        }
    }
    ID3D12Resource_Unmap(upload, 0, NULL);
    for (unsigned int j = 0; j < 3; ++j) {
        D3D12_TEXTURE_COPY_LOCATION src = {0}, dst = {0};
        src.pResource = upload; src.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT; src.PlacedFootprint = footprints[j];
        dst.pResource = textures[j]; dst.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        ID3D12GraphicsCommandList_CopyTextureRegion(list, &dst, 0, 0, 0, &src, NULL);
        D3D12_RESOURCE_BARRIER barrier = {0}; barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        barrier.Transition.pResource = textures[j]; barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_COPY_DEST;
        barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
        ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
    }
    set_resource(params, "Color", textures[0]); set_resource(params, "Depth", textures[1]);
    set_resource(params, "MotionVectors", textures[2]); set_resource(params, "Output", textures[3]);
    set_resource(params, "ExposureTexture", NULL);
    set_resource(params, "TransparencyMask", NULL);
    set_resource(params, "DLSS.Input.Bias.Current.Color.Mask", NULL);
    set_f(params, "Jitter.Offset.X", 0); set_f(params, "Jitter.Offset.Y", 0);
    set_f(params, "MV.Scale.X", 1); set_f(params, "MV.Scale.Y", 1);
    set_f(params, "DLSS.Pre.Exposure", 1); set_f(params, "DLSS.Exposure.Scale", 1);
    set_i(params, "Reset", 1);
    set_ui(params, "DLSS.Render.Subrect.Dimensions.Width", 128);
    set_ui(params, "DLSS.Render.Subrect.Dimensions.Height", 72);
    typedef unsigned int (WINAPI *get_resource_fn)(void *, const char *, ID3D12Resource **);
    get_resource_fn get_resource = (get_resource_fn)vtable[9];
    const char *resource_keys[] = {"Color", "Depth", "MotionVectors", "Output"};
    for (unsigned int j = 0; j < 4; ++j) {
        ID3D12Resource *found = NULL;
        result = get_resource(params, resource_keys[j], &found);
        printf("NGX_FEATURE resource=%s result=0x%08x matched=%d\n", resource_keys[j], result, found == textures[j]);
        if (result != 1 || found != textures[j]) goto cleanup;
    }
    result = evaluate(list, feature, params, NULL);
    printf("NGX_FEATURE evaluate=0x%08x\n", result);
    if (result != 1) goto cleanup;
    heap.Type = D3D12_HEAP_TYPE_READBACK;
    buffer.Width = (UINT64)footprints[3].Footprint.RowPitch * 144;
    NGXF_CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &buffer,
        D3D12_RESOURCE_STATE_COPY_DEST, NULL, &IID_ID3D12Resource, (void **)&readback));
    D3D12_RESOURCE_BARRIER barrier = {0}; barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    barrier.Transition.pResource = textures[3]; barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
    barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
    ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
    D3D12_TEXTURE_COPY_LOCATION src = {0}, dst = {0};
    src.pResource = textures[3]; src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
    dst.pResource = readback; dst.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT; dst.PlacedFootprint = footprints[3];
    ID3D12GraphicsCommandList_CopyTextureRegion(list, &dst, 0, 0, 0, &src, NULL);
    NGXF_CHECK(ID3D12GraphicsCommandList_Close(list));
    NGXF_CHECK(ID3D12Device_CreateFence(device, 0, D3D12_FENCE_FLAG_NONE, &IID_ID3D12Fence, (void **)&fence));
    event = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (!event) goto cleanup;
    ID3D12CommandList *lists[] = {(ID3D12CommandList *)list};
    ID3D12CommandQueue_ExecuteCommandLists(queue, 1, lists); submitted = 1;
    NGXF_CHECK(ID3D12CommandQueue_Signal(queue, fence, 1));
    NGXF_CHECK(ID3D12Fence_SetEventOnCompletion(fence, 1, event));
    if (WaitForSingleObject(event, 15000) != WAIT_OBJECT_0) { printf("NGX_FEATURE GPU timeout\n"); goto cleanup; }
    completed = 1;
    D3D12_RANGE range = {0, (SIZE_T)buffer.Width};
    NGXF_CHECK(ID3D12Resource_Map(readback, 0, &range, &mapped));
    unsigned short *pixel = (unsigned short *)((BYTE *)mapped + 72 * footprints[3].Footprint.RowPitch + 128 * 8);
    /* Half-float RGB: tolerate small reconstruction/rounding differences. */
    passed = abs((int)pixel[0] - 0x3400) <= 32 && abs((int)pixel[1] - 0x3800) <= 32 && abs((int)pixel[2] - 0x3a00) <= 32;
    unsigned int matched = 0;
    for (unsigned int y = 36; y <= 108; y += 36)
        for (unsigned int x = 64; x <= 192; x += 64) {
            unsigned short *sample = (unsigned short *)((BYTE *)mapped + y * footprints[3].Footprint.RowPitch + x * 8);
            if (abs((int)sample[0] - 0x3400) <= 32 && abs((int)sample[1] - 0x3800) <= 32 && abs((int)sample[2] - 0x3a00) <= 32)
                ++matched;
        }
    passed = passed && matched == 9;
    printf("NGX_FEATURE readback_grid=%u/9\n", matched);
    printf("NGX_FEATURE readback=%04x,%04x,%04x,%04x %s\n", pixel[0],pixel[1],pixel[2],pixel[3],passed ? "passed" : "FAILED");
    ID3D12Resource_Unmap(readback, 0, &empty);
cleanup:
    /* A failed fence leaves resources in flight. The disposable probe process
     * owns them until exit; never release memory still referenced by the GPU. */
    if (submitted && !completed) { fflush(NULL); ExitProcess(1); }
    if (feature) release(feature);
    if (params) destroy(params);
    for (unsigned int j = 0; j < 4; ++j) if (textures[j]) ID3D12Resource_Release(textures[j]);
    if (upload) ID3D12Resource_Release(upload);
    if (readback) ID3D12Resource_Release(readback);
    if (fence) ID3D12Fence_Release(fence);
    if (event) CloseHandle(event);
    if (list) ID3D12GraphicsCommandList_Release(list);
    if (allocator) ID3D12CommandAllocator_Release(allocator);
    if (queue) ID3D12CommandQueue_Release(queue);
#undef NGXF_CHECK
    return passed;
}
