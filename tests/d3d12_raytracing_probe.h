/* Build real BLAS/TLAS through D3DMetal, not merely a capability query. */
static ID3D12Heap *dxr_heaps[3];
static unsigned dxr_heap_count;
static HRESULT dxr_buffer(ID3D12Device *device, UINT64 size, D3D12_HEAP_TYPE type,
                          D3D12_RESOURCE_STATES state, ID3D12Resource **resource) {
    D3D12_HEAP_PROPERTIES heap = {0};
    heap.Type = type;
    D3D12_RESOURCE_DESC desc = {0};
    desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    desc.Width = (size + 255) & ~255ull;
    desc.Height = desc.DepthOrArraySize = desc.MipLevels = 1;
    desc.SampleDesc.Count = 1;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    desc.Flags = type == D3D12_HEAP_TYPE_DEFAULT ? D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS : D3D12_RESOURCE_FLAG_NONE;
    if (type == D3D12_HEAP_TYPE_DEFAULT && getenv("BOM_PROBE_DXR_PLACED")) {
        D3D12_HEAP_DESC heap_desc = {0};
        heap_desc.SizeInBytes = (desc.Width + 65535) & ~65535ull;
        heap_desc.Properties = heap;
        if (getenv("BOM_PROBE_DXR_CPU_HEAP")) {
            heap_desc.Properties.Type = D3D12_HEAP_TYPE_CUSTOM;
            heap_desc.Properties.CPUPageProperty = D3D12_CPU_PAGE_PROPERTY_WRITE_BACK;
            heap_desc.Properties.MemoryPoolPreference = D3D12_MEMORY_POOL_L0;
        }
        heap_desc.Flags = D3D12_HEAP_FLAG_ALLOW_ONLY_BUFFERS;
        if (getenv("BOM_PROBE_DXR_SHARED")) heap_desc.Flags |= D3D12_HEAP_FLAG_SHARED;
        ID3D12Heap *placed = NULL;
        HRESULT hr = ID3D12Device_CreateHeap(device, &heap_desc, &IID_ID3D12Heap, (void **)&placed);
        if (FAILED(hr)) return hr;
        if (dxr_heap_count >= 3) { ID3D12Heap_Release(placed); return E_FAIL; }
        dxr_heaps[dxr_heap_count++] = placed;
        return ID3D12Device_CreatePlacedResource(device, placed, 0, &desc, state, NULL,
                                                &IID_ID3D12Resource, (void **)resource);
    }
    return ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE,
        &desc, state, NULL, &IID_ID3D12Resource, (void **)resource);
}

static int probe_dxr_build(ID3D12Device *device) {
    ID3D12Device5 *rt = NULL;
    ID3D12CommandQueue *queue = NULL;
    ID3D12CommandAllocator *allocator = NULL;
    ID3D12GraphicsCommandList4 *list = NULL;
    ID3D12Resource *vertices = NULL, *scratch = NULL, *blas = NULL, *tlas = NULL, *instances = NULL;
    ID3D12Fence *fence = NULL;
    HANDLE event = NULL;
    int passed = 0;
    HRESULT hr;
#define DXR_CHECK(call) do { hr = (call); if (FAILED(hr)) { \
    printf("DXR_BUILD failed=%s hr=0x%08lx\n", #call, (unsigned long)hr); goto cleanup; } } while (0)
    DXR_CHECK(ID3D12Device_QueryInterface(device, &IID_ID3D12Device5, (void **)&rt));
    const float positions[] = {-0.8f,-0.8f,0, 0.8f,-0.8f,0, 0,0.8f,0};
    DXR_CHECK(dxr_buffer(device, sizeof(positions), D3D12_HEAP_TYPE_UPLOAD,
                         D3D12_RESOURCE_STATE_GENERIC_READ, &vertices));
    void *mapped;
    D3D12_RANGE empty = {0, 0};
    DXR_CHECK(ID3D12Resource_Map(vertices, 0, &empty, &mapped));
    memcpy(mapped, positions, sizeof(positions));
    ID3D12Resource_Unmap(vertices, 0, NULL);
    D3D12_RAYTRACING_GEOMETRY_DESC geometry = {0};
    geometry.Type = D3D12_RAYTRACING_GEOMETRY_TYPE_TRIANGLES;
    geometry.Flags = D3D12_RAYTRACING_GEOMETRY_FLAG_OPAQUE;
    geometry.Triangles.VertexFormat = DXGI_FORMAT_R32G32B32_FLOAT;
    geometry.Triangles.VertexCount = 3;
    geometry.Triangles.VertexBuffer.StartAddress = ID3D12Resource_GetGPUVirtualAddress(vertices);
    geometry.Triangles.VertexBuffer.StrideInBytes = 3 * sizeof(float);
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_INPUTS bottom = {0}, top = {0};
    bottom.Type = D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL;
    bottom.Flags = D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE;
    bottom.DescsLayout = D3D12_ELEMENTS_LAYOUT_ARRAY;
    bottom.NumDescs = 1;
    bottom.pGeometryDescs = &geometry;
    top.Type = D3D12_RAYTRACING_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL;
    top.Flags = D3D12_RAYTRACING_ACCELERATION_STRUCTURE_BUILD_FLAG_PREFER_FAST_TRACE;
    top.DescsLayout = D3D12_ELEMENTS_LAYOUT_ARRAY;
    top.NumDescs = 1;
    D3D12_RAYTRACING_ACCELERATION_STRUCTURE_PREBUILD_INFO bs = {0}, ts = {0};
    ID3D12Device5_GetRaytracingAccelerationStructurePrebuildInfo(rt, &bottom, &bs);
    ID3D12Device5_GetRaytracingAccelerationStructurePrebuildInfo(rt, &top, &ts);
    printf("DXR_BUILD prebuild blas=%llu tlas=%llu scratch=%llu,%llu\n",
           bs.ResultDataMaxSizeInBytes, ts.ResultDataMaxSizeInBytes, bs.ScratchDataSizeInBytes, ts.ScratchDataSizeInBytes);
    if (!bs.ResultDataMaxSizeInBytes || !ts.ResultDataMaxSizeInBytes ||
        !bs.ScratchDataSizeInBytes || !ts.ScratchDataSizeInBytes) goto cleanup;
    DXR_CHECK(dxr_buffer(device, bs.ResultDataMaxSizeInBytes, D3D12_HEAP_TYPE_DEFAULT,
                         D3D12_RESOURCE_STATE_RAYTRACING_ACCELERATION_STRUCTURE, &blas));
    DXR_CHECK(dxr_buffer(device, ts.ResultDataMaxSizeInBytes, D3D12_HEAP_TYPE_DEFAULT,
                         D3D12_RESOURCE_STATE_RAYTRACING_ACCELERATION_STRUCTURE, &tlas));
    DXR_CHECK(dxr_buffer(device, bs.ScratchDataSizeInBytes > ts.ScratchDataSizeInBytes ?
                         bs.ScratchDataSizeInBytes : ts.ScratchDataSizeInBytes, D3D12_HEAP_TYPE_DEFAULT,
                         D3D12_RESOURCE_STATE_UNORDERED_ACCESS, &scratch));
    D3D12_RAYTRACING_INSTANCE_DESC instance = {0};
    instance.Transform[0][0] = instance.Transform[1][1] = instance.Transform[2][2] = 1;
    instance.InstanceMask = 0xff;
    instance.AccelerationStructure = ID3D12Resource_GetGPUVirtualAddress(blas);
    DXR_CHECK(dxr_buffer(device, sizeof(instance), D3D12_HEAP_TYPE_UPLOAD,
                         D3D12_RESOURCE_STATE_GENERIC_READ, &instances));
    DXR_CHECK(ID3D12Resource_Map(instances, 0, &empty, &mapped));
    memcpy(mapped, &instance, sizeof(instance));
    ID3D12Resource_Unmap(instances, 0, NULL);
    top.InstanceDescs = ID3D12Resource_GetGPUVirtualAddress(instances);
    D3D12_COMMAND_QUEUE_DESC qdesc = {0};
    qdesc.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    DXR_CHECK(ID3D12Device_CreateCommandQueue(device, &qdesc, &IID_ID3D12CommandQueue, (void **)&queue));
    DXR_CHECK(ID3D12Device_CreateCommandAllocator(device, D3D12_COMMAND_LIST_TYPE_DIRECT,
                                                 &IID_ID3D12CommandAllocator, (void **)&allocator));
    DXR_CHECK(ID3D12Device_CreateCommandList(device, 0, D3D12_COMMAND_LIST_TYPE_DIRECT, allocator,
                                           NULL, &IID_ID3D12GraphicsCommandList4, (void **)&list));
    D3D12_BUILD_RAYTRACING_ACCELERATION_STRUCTURE_DESC build = {0};
    build.Inputs = bottom;
    build.DestAccelerationStructureData = ID3D12Resource_GetGPUVirtualAddress(blas);
    build.ScratchAccelerationStructureData = ID3D12Resource_GetGPUVirtualAddress(scratch);
    printf("DXR_BUILD encoding BLAS\n");
    ID3D12GraphicsCommandList4_BuildRaytracingAccelerationStructure(list, &build, 0, NULL);
    D3D12_RESOURCE_BARRIER barrier = {0};
    barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_UAV;
    barrier.UAV.pResource = blas;
    ID3D12GraphicsCommandList4_ResourceBarrier(list, 1, &barrier);
    barrier.UAV.pResource = scratch;
    ID3D12GraphicsCommandList4_ResourceBarrier(list, 1, &barrier);
    build.Inputs = top;
    build.DestAccelerationStructureData = ID3D12Resource_GetGPUVirtualAddress(tlas);
    printf("DXR_BUILD encoding TLAS\n");
    ID3D12GraphicsCommandList4_BuildRaytracingAccelerationStructure(list, &build, 0, NULL);
    DXR_CHECK(ID3D12GraphicsCommandList4_Close(list));
    DXR_CHECK(ID3D12Device_CreateFence(device, 0, D3D12_FENCE_FLAG_NONE, &IID_ID3D12Fence, (void **)&fence));
    event = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (!event) goto cleanup;
    ID3D12CommandList *commands[] = {(ID3D12CommandList *)list};
    ID3D12CommandQueue_ExecuteCommandLists(queue, 1, commands);
    DXR_CHECK(ID3D12CommandQueue_Signal(queue, fence, 1));
    DXR_CHECK(ID3D12Fence_SetEventOnCompletion(fence, 1, event));
    if (WaitForSingleObject(event, 10000) != WAIT_OBJECT_0) {
        printf("DXR_BUILD GPU fence timed out\n");
        /* Process teardown keeps incomplete GPU resources from being reused. */
        ExitProcess(6);
    }
    DXR_CHECK(ID3D12Device_GetDeviceRemovedReason(device));
    passed = 1;
cleanup:
    printf("DXR_BUILD %s (BLAS/TLAS completion only; traversal untested)\n", passed ? "passed" : "failed");
    if (event) CloseHandle(event);
    if (fence) ID3D12Fence_Release(fence);
    if (list) ID3D12GraphicsCommandList4_Release(list);
    if (allocator) ID3D12CommandAllocator_Release(allocator);
    if (queue) ID3D12CommandQueue_Release(queue);
    if (instances) ID3D12Resource_Release(instances);
    if (tlas) ID3D12Resource_Release(tlas);
    if (blas) ID3D12Resource_Release(blas);
    if (scratch) ID3D12Resource_Release(scratch);
    if (vertices) ID3D12Resource_Release(vertices);
    if (rt) ID3D12Device5_Release(rt);
    while (dxr_heap_count) {
        --dxr_heap_count;
        ID3D12Heap_Release(dxr_heaps[dxr_heap_count]);
    }
    return passed;
#undef DXR_CHECK
}
