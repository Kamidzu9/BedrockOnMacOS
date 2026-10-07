/* Two draws with different root CBVs; verify both colors through GPU readback. */
#include <d3dcompiler.h>

typedef HRESULT (WINAPI *compile_shader_fn)(LPCVOID, SIZE_T, LPCSTR,
    const D3D_SHADER_MACRO *, ID3DInclude *, LPCSTR, LPCSTR, UINT, UINT,
    ID3DBlob **, ID3DBlob **);

static int probe_indirect_pixels(ID3D12Device *device, ID3D12RootSignature *root,
        ID3D12CommandSignature *signature, int indirect) {
    const char *mode = indirect ? "indirect" : "direct";
    const char *shader =
        "cbuffer Params : register(b0) { float4 color; float4 transform; };"
        "float4 vs(uint id : SV_VertexID) : SV_Position {"
        "float2 p = id == 0 ? float2(-1,-1) : id == 1 ? float2(-1,3) : float2(3,-1);"
        "return float4(p * transform.xy + transform.zw,0,1); }"
        "float4 ps() : SV_Target { return color; }";
    HMODULE compiler = LoadLibraryA("d3dcompiler_47.dll");
    compile_shader_fn compile = compiler ? (compile_shader_fn)GetProcAddress(compiler, "D3DCompile") : NULL;
    ID3DBlob *vs = NULL, *ps = NULL, *error = NULL;
    ID3D12PipelineState *pipeline = NULL;
    ID3D12CommandQueue *queue = NULL;
    ID3D12CommandAllocator *allocator = NULL;
    ID3D12GraphicsCommandList *list = NULL;
    ID3D12DescriptorHeap *rtv_heap = NULL;
    ID3D12Resource *target = NULL, *upload = NULL, *readback = NULL;
    ID3D12Fence *fence = NULL;
    HANDLE event = NULL;
    HRESULT hr = E_NOINTERFACE;
    int passed = 0;
#define CHECK(call) do { hr = (call); if (FAILED(hr)) { printf("PIXELS %s failed=%s hr=0x%08lx\n", mode, #call, (unsigned long)hr); goto cleanup; } } while (0)
    if (!compile) goto cleanup;
    CHECK(compile(shader, strlen(shader), "probe", NULL, NULL, "vs", "vs_5_0", 0, 0, &vs, &error));
    if (error) { ID3D10Blob_Release(error); error = NULL; }
    CHECK(compile(shader, strlen(shader), "probe", NULL, NULL, "ps", "ps_5_0", 0, 0, &ps, &error));
    D3D12_GRAPHICS_PIPELINE_STATE_DESC pso = {0};
    pso.pRootSignature = root;
    pso.VS.pShaderBytecode = ID3D10Blob_GetBufferPointer(vs);
    pso.VS.BytecodeLength = ID3D10Blob_GetBufferSize(vs);
    pso.PS.pShaderBytecode = ID3D10Blob_GetBufferPointer(ps);
    pso.PS.BytecodeLength = ID3D10Blob_GetBufferSize(ps);
    pso.BlendState.RenderTarget[0].SrcBlend = D3D12_BLEND_ONE;
    pso.BlendState.RenderTarget[0].DestBlend = D3D12_BLEND_ZERO;
    pso.BlendState.RenderTarget[0].BlendOp = D3D12_BLEND_OP_ADD;
    pso.BlendState.RenderTarget[0].SrcBlendAlpha = D3D12_BLEND_ONE;
    pso.BlendState.RenderTarget[0].DestBlendAlpha = D3D12_BLEND_ZERO;
    pso.BlendState.RenderTarget[0].BlendOpAlpha = D3D12_BLEND_OP_ADD;
    pso.BlendState.RenderTarget[0].LogicOp = D3D12_LOGIC_OP_NOOP;
    pso.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
    pso.SampleMask = UINT_MAX;
    pso.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
    pso.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    pso.RasterizerState.DepthClipEnable = TRUE;
    pso.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ZERO;
    pso.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_ALWAYS;
    pso.DepthStencilState.StencilReadMask = D3D12_DEFAULT_STENCIL_READ_MASK;
    pso.DepthStencilState.StencilWriteMask = D3D12_DEFAULT_STENCIL_WRITE_MASK;
    pso.DepthStencilState.FrontFace.StencilFailOp = D3D12_STENCIL_OP_KEEP;
    pso.DepthStencilState.FrontFace.StencilDepthFailOp = D3D12_STENCIL_OP_KEEP;
    pso.DepthStencilState.FrontFace.StencilPassOp = D3D12_STENCIL_OP_KEEP;
    pso.DepthStencilState.FrontFace.StencilFunc = D3D12_COMPARISON_FUNC_ALWAYS;
    pso.DepthStencilState.BackFace = pso.DepthStencilState.FrontFace;
    pso.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    pso.NumRenderTargets = 1;
    pso.RTVFormats[0] = DXGI_FORMAT_R8G8B8A8_UNORM;
    pso.SampleDesc.Count = 1;
    CHECK(ID3D12Device_CreateGraphicsPipelineState(device, &pso, &IID_ID3D12PipelineState, (void **)&pipeline));
    D3D12_COMMAND_QUEUE_DESC queue_desc = {0};
    CHECK(ID3D12Device_CreateCommandQueue(device, &queue_desc, &IID_ID3D12CommandQueue, (void **)&queue));
    CHECK(ID3D12Device_CreateCommandAllocator(device, D3D12_COMMAND_LIST_TYPE_DIRECT, &IID_ID3D12CommandAllocator, (void **)&allocator));
    CHECK(ID3D12Device_CreateCommandList(device, 0, D3D12_COMMAND_LIST_TYPE_DIRECT, allocator, pipeline, &IID_ID3D12GraphicsCommandList, (void **)&list));
    D3D12_HEAP_PROPERTIES heap = {0};
    heap.Type = D3D12_HEAP_TYPE_DEFAULT;
    D3D12_RESOURCE_DESC desc = {0};
    desc.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
    desc.Width = 32; desc.Height = 16; desc.DepthOrArraySize = 1; desc.MipLevels = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1; desc.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_RENDER_TARGET, NULL, &IID_ID3D12Resource, (void **)&target));
    desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    desc.Width = 1024; desc.Height = 1; desc.Format = DXGI_FORMAT_UNKNOWN;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR; desc.Flags = D3D12_RESOURCE_FLAG_NONE;
    heap.Type = D3D12_HEAP_TYPE_UPLOAD;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_GENERIC_READ, NULL, &IID_ID3D12Resource, (void **)&upload));
    heap.Type = D3D12_HEAP_TYPE_READBACK;
    desc.Width = 4096;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST, NULL, &IID_ID3D12Resource, (void **)&readback));
    D3D12_DESCRIPTOR_HEAP_DESC heap_desc = {0};
    heap_desc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV; heap_desc.NumDescriptors = 1;
    CHECK(ID3D12Device_CreateDescriptorHeap(device, &heap_desc, &IID_ID3D12DescriptorHeap, (void **)&rtv_heap));
    D3D12_CPU_DESCRIPTOR_HANDLE rtv;
    /* MinGW's C ABI uses the explicit structure-return slot. */
    rtv_heap->lpVtbl->GetCPUDescriptorHandleForHeapStart(rtv_heap, &rtv);
    ID3D12Device_CreateRenderTargetView(device, target, NULL, rtv);
    BYTE *mapped = NULL;
    D3D12_RANGE no_read = {0,0};
    CHECK(ID3D12Resource_Map(upload, 0, &no_read, (void **)&mapped));
    memset(mapped, 0, 1024);
    const float cbv0[8] = {1,0,0,1, .5f,1,-.5f,0};
    const float cbv1[8] = {0,1,0,1, .5f,1, .5f,0};
    memcpy(mapped, cbv0, sizeof cbv0);
    memcpy(mapped + 256, cbv1, sizeof cbv1);
    UINT64 address = ID3D12Resource_GetGPUVirtualAddress(upload);
    const D3D12_DRAW_ARGUMENTS draw = {3,1,0,0};
    for (unsigned i = 0; i < 2; i++) {
        UINT64 cbv = address + i * 256;
        memcpy(mapped + 512 + i * 24, &cbv, 8);
        memcpy(mapped + 520 + i * 24, &draw, sizeof draw);
    }
    ID3D12Resource_Unmap(upload, 0, NULL);
    const float black[4] = {0,0,0,1};
    D3D12_VIEWPORT viewport = {0,0,32,16,0,1};
    D3D12_RECT scissor = {0,0,32,16};
    ID3D12GraphicsCommandList_ClearRenderTargetView(list, rtv, black, 0, NULL);
    ID3D12GraphicsCommandList_OMSetRenderTargets(list, 1, &rtv, TRUE, NULL);
    ID3D12GraphicsCommandList_RSSetViewports(list, 1, &viewport);
    ID3D12GraphicsCommandList_RSSetScissorRects(list, 1, &scissor);
    ID3D12GraphicsCommandList_SetGraphicsRootSignature(list, root);
    ID3D12GraphicsCommandList_IASetPrimitiveTopology(list, D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D12GraphicsCommandList_SetGraphicsRootConstantBufferView(list, 0, address);
    if (indirect) ID3D12GraphicsCommandList_ExecuteIndirect(list, signature, 2, upload, 512, NULL, 0);
    else for (unsigned i = 0; i < 2; i++) {
        ID3D12GraphicsCommandList_SetGraphicsRootConstantBufferView(list, 0, address + i * 256);
        ID3D12GraphicsCommandList_DrawInstanced(list, 3, 1, 0, 0);
    }
    D3D12_RESOURCE_BARRIER barrier = {0};
    barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    barrier.Transition.pResource = target;
    barrier.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
    barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
    ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
    D3D12_TEXTURE_COPY_LOCATION src = {0}, dst = {0};
    src.pResource = target; src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
    dst.pResource = readback; dst.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    dst.PlacedFootprint.Footprint.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    dst.PlacedFootprint.Footprint.Width = 32; dst.PlacedFootprint.Footprint.Height = 16;
    dst.PlacedFootprint.Footprint.Depth = 1; dst.PlacedFootprint.Footprint.RowPitch = 256;
    ID3D12GraphicsCommandList_CopyTextureRegion(list, &dst, 0,0,0, &src, NULL);
    CHECK(ID3D12GraphicsCommandList_Close(list));
    CHECK(ID3D12Device_CreateFence(device, 0, D3D12_FENCE_FLAG_NONE, &IID_ID3D12Fence, (void **)&fence));
    ID3D12CommandList *commands = (ID3D12CommandList *)list;
    ID3D12CommandQueue_ExecuteCommandLists(queue, 1, &commands);
    CHECK(ID3D12CommandQueue_Signal(queue, fence, 1));
    event = CreateEventA(NULL, FALSE, FALSE, NULL);
    if (!event) goto cleanup;
    CHECK(ID3D12Fence_SetEventOnCompletion(fence, 1, event));
    if (WaitForSingleObject(event, 15000) != WAIT_OBJECT_0) {
        printf("PIXELS %s fence-timeout\n", mode);
        /* In-flight resources are kept until the diagnostic process exits. */
        return 0;
    }
    D3D12_RANGE read_range = {0,4096};
    CHECK(ID3D12Resource_Map(readback, 0, &read_range, (void **)&mapped));
    BYTE *left = mapped + 8 * 256 + 4 * 4;
    BYTE *right = mapped + 8 * 256 + 28 * 4;
    passed = left[0] > 250 && left[1] < 5 && left[2] < 5 &&
        right[0] < 5 && right[1] > 250 && right[2] < 5;
    printf("PIXELS %s left=%u,%u,%u right=%u,%u,%u %s\n", mode,
        left[0],left[1],left[2],right[0],right[1],right[2], passed ? "PASS" : "FAIL");
    ID3D12Resource_Unmap(readback, 0, &no_read);
cleanup:
    if (event) CloseHandle(event);
    if (fence) ID3D12Fence_Release(fence);
    if (list) ID3D12GraphicsCommandList_Release(list);
    if (allocator) ID3D12CommandAllocator_Release(allocator);
    if (queue) ID3D12CommandQueue_Release(queue);
    if (rtv_heap) ID3D12DescriptorHeap_Release(rtv_heap);
    if (target) ID3D12Resource_Release(target);
    if (upload) ID3D12Resource_Release(upload);
    if (readback) ID3D12Resource_Release(readback);
    if (pipeline) ID3D12PipelineState_Release(pipeline);
    if (error) ID3D10Blob_Release(error);
    if (vs) ID3D10Blob_Release(vs);
    if (ps) ID3D10Blob_Release(ps);
    if (compiler) FreeLibrary(compiler);
#undef CHECK
    return passed;
}
