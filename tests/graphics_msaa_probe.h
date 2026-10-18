/* Isolate MSAA rendering, texture sampling, blending and resolve by readback. */

static int probe_msaa_pixels(ID3D12Device *device, ID3D12RootSignature *root,
        unsigned samples, int blend, UINT sample_mask, int post_resolve_ui, int textured) {
    char mode[96];
    snprintf(mode, sizeof(mode), "msaa=%u pso=%u blend=%d mask=%08x postUI=%d tex=%d", samples, post_resolve_ui ? 1 : samples, blend, sample_mask, post_resolve_ui, textured);
    const char *shader =
        "cbuffer Params : register(b0) { float4 color; float4 transform; };"
        "float4 vs(uint id : SV_VertexID) : SV_Position {"
        "float2 p = id == 0 ? float2(-1,-1) : id == 1 ? float2(-1,3) : float2(3,-1);"
        "return float4(p * transform.xy + transform.zw,0,1); }"
        "float4 ps() : SV_Target { return color; }";
    if (textured) shader =
        "cbuffer Params:register(b0){float4 color;float4 transform;};"
        "Texture2D<float4> image:register(t0);SamplerState pointSampler:register(s0);"
        "struct V{float4 pos:SV_Position;float4 col:COLOR0;float2 uv:TEXCOORD0;};"
        "V vs(uint id:SV_VertexID){float2 p=id==0?float2(-1,-1):id==1?float2(-1,3):float2(3,-1);"
        "V v;v.pos=float4(p*transform.xy+transform.zw,0,1);v.col=float4(1,1,1,color.a);v.uv=p*.5+.5;return v;}"
        "float4 ps(V v):SV_Target{return image.Sample(pointSampler,v.uv)*v.col;}";
    HMODULE compiler = LoadLibraryA("d3dcompiler_47.dll");
    compile_shader_fn compile = compiler ? (compile_shader_fn)GetProcAddress(compiler, "D3DCompile") : NULL;
    ID3DBlob *vs = NULL, *ps = NULL, *error = NULL;
    ID3D12PipelineState *pipeline = NULL;
    ID3D12CommandQueue *queue = NULL;
    ID3D12CommandAllocator *allocator = NULL;
    ID3D12GraphicsCommandList *list = NULL;
    ID3D12DescriptorHeap *rtv_heap = NULL, *srv_heap = NULL;
    ID3D12Resource *target = NULL, *resolved = NULL, *upload = NULL, *readback = NULL, *texture = NULL;
    ID3D12Fence *fence = NULL;
    HANDLE event = NULL;
    HRESULT hr = E_NOINTERFACE;
    int passed = 0;
#define CHECK(call) do { hr = (call); if (FAILED(hr)) { printf("PIXELS %s failed=%s hr=0x%08lx\n", mode, #call, (unsigned long)hr); goto cleanup; } } while (0)
    if (!compile) goto cleanup;
    CHECK(compile(shader, strlen(shader), "probe", NULL, NULL, "vs", "vs_5_0", 0, 0, &vs, &error));
    if (error) { ID3D10Blob_Release(error); error = NULL; }
    CHECK(compile(shader, strlen(shader), "probe", NULL, NULL, "ps", "ps_5_0", 0, 0, &ps, &error));
    const char *external = textured ? getenv("BOM_MSAA_PIXEL_SHADER") : NULL;
    if (external && *external) {
        FILE *file=fopen(external,"rb");if(!file)goto cleanup;
        fseek(file,0,SEEK_END);long length=ftell(file);rewind(file);
        if(length<32||length>16*1024*1024){fclose(file);goto cleanup;}
        typedef HRESULT (WINAPI *create_blob_fn)(SIZE_T,ID3DBlob**);
        create_blob_fn create_blob=(create_blob_fn)GetProcAddress(compiler,"D3DCreateBlob");
        ID3D10Blob_Release(ps);ps=NULL;
        if(!create_blob){fclose(file);goto cleanup;}
        hr=create_blob((SIZE_T)length,&ps);
        if(FAILED(hr)){fclose(file);goto cleanup;}
        size_t got=fread(ID3D10Blob_GetBufferPointer(ps),1,(size_t)length,file);fclose(file);
        if(got!=(size_t)length)goto cleanup;
    }
    D3D12_GRAPHICS_PIPELINE_STATE_DESC pso = {0};
    pso.pRootSignature = root;
    pso.VS.pShaderBytecode = ID3D10Blob_GetBufferPointer(vs);
    pso.VS.BytecodeLength = ID3D10Blob_GetBufferSize(vs);
    pso.PS.pShaderBytecode = ID3D10Blob_GetBufferPointer(ps);
    pso.PS.BytecodeLength = ID3D10Blob_GetBufferSize(ps);
    pso.BlendState.RenderTarget[0].BlendEnable = blend;
    pso.BlendState.RenderTarget[0].SrcBlend = D3D12_BLEND_SRC_ALPHA;
    pso.BlendState.RenderTarget[0].DestBlend = D3D12_BLEND_INV_SRC_ALPHA;
    pso.BlendState.RenderTarget[0].BlendOp = D3D12_BLEND_OP_ADD;
    pso.BlendState.RenderTarget[0].SrcBlendAlpha = D3D12_BLEND_ONE;
    pso.BlendState.RenderTarget[0].DestBlendAlpha = D3D12_BLEND_INV_SRC_ALPHA;
    pso.BlendState.RenderTarget[0].BlendOpAlpha = D3D12_BLEND_OP_ADD;
    pso.BlendState.RenderTarget[0].LogicOp = D3D12_LOGIC_OP_NOOP;
    pso.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
    pso.SampleMask = sample_mask;
    pso.RasterizerState.MultisampleEnable = samples > 1;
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
    pso.SampleDesc.Count = post_resolve_ui ? 1 : samples;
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
    desc.SampleDesc.Count = samples; desc.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_RENDER_TARGET, NULL, &IID_ID3D12Resource, (void **)&target));
    desc.SampleDesc.Count = 1;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_RESOLVE_DEST, NULL, &IID_ID3D12Resource, (void **)&resolved));
    desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    desc.Width = 2048; desc.Height = 1; desc.Format = DXGI_FORMAT_UNKNOWN;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR; desc.Flags = D3D12_RESOURCE_FLAG_NONE;
    heap.Type = D3D12_HEAP_TYPE_UPLOAD;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_GENERIC_READ, NULL, &IID_ID3D12Resource, (void **)&upload));
    heap.Type = D3D12_HEAP_TYPE_READBACK;
    desc.Width = 4096;
    CHECK(ID3D12Device_CreateCommittedResource(device, &heap, D3D12_HEAP_FLAG_NONE, &desc, D3D12_RESOURCE_STATE_COPY_DEST, NULL, &IID_ID3D12Resource, (void **)&readback));
    D3D12_DESCRIPTOR_HEAP_DESC heap_desc = {0};
    heap_desc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV; heap_desc.NumDescriptors = 2;
    CHECK(ID3D12Device_CreateDescriptorHeap(device, &heap_desc, &IID_ID3D12DescriptorHeap, (void **)&rtv_heap));
    D3D12_CPU_DESCRIPTOR_HANDLE rtv;
    /* MinGW's C ABI uses the explicit structure-return slot. */
    rtv_heap->lpVtbl->GetCPUDescriptorHandleForHeapStart(rtv_heap, &rtv);
    ID3D12Device_CreateRenderTargetView(device, target, NULL, rtv);
    D3D12_CPU_DESCRIPTOR_HANDLE resolved_rtv = rtv;
    resolved_rtv.ptr += ID3D12Device_GetDescriptorHandleIncrementSize(device, D3D12_DESCRIPTOR_HEAP_TYPE_RTV);
    ID3D12Device_CreateRenderTargetView(device, resolved, NULL, resolved_rtv);
    BYTE *mapped = NULL;
    D3D12_RANGE no_read = {0,0};
    CHECK(ID3D12Resource_Map(upload, 0, &no_read, (void **)&mapped));
    memset(mapped, 0, 2048);
    const float cbv0[8] = {1,0,0,.5f, .5f,1,-.5f,0};
    const float cbv1[8] = {0,1,0,.5f, .5f,1, .5f,0};
    memcpy(mapped, cbv0, sizeof cbv0);
    memcpy(mapped + 256, cbv1, sizeof cbv1);
    UINT64 address = ID3D12Resource_GetGPUVirtualAddress(upload);
    const BYTE checker[16]={255,0,0,255, 0,255,0,255, 0,0,255,255, 255,255,255,255};
    memcpy(mapped+512,checker,8);memcpy(mapped+768,checker+8,8);
    /* The local sprite shader uses HudOpacity, rather than vertex alpha. */
    const float fragment_uniforms[8]={external && *external ? .5f : 1.f,1,1,1, 1,1,1,1};
    memcpy(mapped+1024,fragment_uniforms,sizeof fragment_uniforms);
    ID3D12Resource_Unmap(upload, 0, NULL);
    if (textured) {
        D3D12_RESOURCE_DESC image={.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D,.Width=2,.Height=2,.DepthOrArraySize=1,.MipLevels=1,.Format=DXGI_FORMAT_R8G8B8A8_UNORM,.SampleDesc={1,0}};
        heap.Type=D3D12_HEAP_TYPE_DEFAULT;
        CHECK(ID3D12Device_CreateCommittedResource(device,&heap,D3D12_HEAP_FLAG_NONE,&image,D3D12_RESOURCE_STATE_COPY_DEST,NULL,&IID_ID3D12Resource,(void**)&texture));
        D3D12_TEXTURE_COPY_LOCATION image_dst={.pResource=texture,.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX};
        D3D12_TEXTURE_COPY_LOCATION image_src={.pResource=upload,.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT,.PlacedFootprint={.Offset=512,.Footprint={DXGI_FORMAT_R8G8B8A8_UNORM,2,2,1,256}}};
        ID3D12GraphicsCommandList_CopyTextureRegion(list,&image_dst,0,0,0,&image_src,NULL);
        D3D12_RESOURCE_BARRIER ready={.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION,.Transition={.pResource=texture,.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES,.StateBefore=D3D12_RESOURCE_STATE_COPY_DEST,.StateAfter=D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE}};
        ID3D12GraphicsCommandList_ResourceBarrier(list,1,&ready);
        D3D12_DESCRIPTOR_HEAP_DESC srv_desc={.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,.NumDescriptors=1,.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
        CHECK(ID3D12Device_CreateDescriptorHeap(device,&srv_desc,&IID_ID3D12DescriptorHeap,(void**)&srv_heap));
        D3D12_CPU_DESCRIPTOR_HANDLE srv_cpu;D3D12_GPU_DESCRIPTOR_HANDLE srv_gpu;
        srv_heap->lpVtbl->GetCPUDescriptorHandleForHeapStart(srv_heap,&srv_cpu);
        srv_heap->lpVtbl->GetGPUDescriptorHandleForHeapStart(srv_heap,&srv_gpu);
        D3D12_SHADER_RESOURCE_VIEW_DESC srv={.Format=DXGI_FORMAT_R8G8B8A8_UNORM,.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D,.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING,.Texture2D={.MipLevels=1}};
        ID3D12Device_CreateShaderResourceView(device,texture,&srv,srv_cpu);
        ID3D12GraphicsCommandList_SetDescriptorHeaps(list,1,&srv_heap);
        ID3D12GraphicsCommandList_SetGraphicsRootSignature(list,root);
        ID3D12GraphicsCommandList_SetGraphicsRootDescriptorTable(list,1,srv_gpu);
        ID3D12GraphicsCommandList_SetGraphicsRootConstantBufferView(list,2,address+1024);
    }
    const float black[4] = {0,0,1,1};
    D3D12_VIEWPORT viewport = {0,0,32,16,0,1};
    D3D12_RECT scissor = {0,0,32,16};
    ID3D12GraphicsCommandList_ClearRenderTargetView(list, rtv, black, 0, NULL);
    ID3D12GraphicsCommandList_OMSetRenderTargets(list, 1, &rtv, TRUE, NULL);
    ID3D12GraphicsCommandList_RSSetViewports(list, 1, &viewport);
    ID3D12GraphicsCommandList_RSSetScissorRects(list, 1, &scissor);
    ID3D12GraphicsCommandList_SetGraphicsRootSignature(list, root);
    ID3D12GraphicsCommandList_IASetPrimitiveTopology(list, D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D12GraphicsCommandList_SetGraphicsRootConstantBufferView(list, 0, address);
    for (unsigned i = 0; i < (post_resolve_ui ? 0u : 2u); i++) {
        D3D12_RECT half = {(LONG)i * 16, 0, (LONG)(i + 1) * 16, 16};
        ID3D12GraphicsCommandList_RSSetScissorRects(list, 1, &half);
        ID3D12GraphicsCommandList_SetGraphicsRootConstantBufferView(list, 0, address + i * 256);
        ID3D12GraphicsCommandList_DrawInstanced(list, 3, 1, 0, 0);
    }
    D3D12_RESOURCE_BARRIER barrier = {0};
    barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    barrier.Transition.pResource = target;
    barrier.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
    barrier.Transition.StateAfter = samples > 1 ? D3D12_RESOURCE_STATE_RESOLVE_SOURCE : D3D12_RESOURCE_STATE_COPY_SOURCE;
    ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
    if (samples > 1) {
        ID3D12GraphicsCommandList_ResolveSubresource(list, resolved, 0, target, 0, DXGI_FORMAT_R8G8B8A8_UNORM);
        barrier.Transition.pResource = resolved;
        barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RESOLVE_DEST;
        if (post_resolve_ui) {
            barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_RENDER_TARGET;
            ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
            ID3D12GraphicsCommandList_OMSetRenderTargets(list, 0, NULL, TRUE, NULL);
            ID3D12GraphicsCommandList_OMSetRenderTargets(list, 1, &resolved_rtv, TRUE, NULL);
            for (unsigned i=0;i<2;++i) {
                D3D12_RECT half={(LONG)i*16,0,(LONG)(i+1)*16,16};
                ID3D12GraphicsCommandList_RSSetScissorRects(list,1,&half);
                ID3D12GraphicsCommandList_SetGraphicsRootConstantBufferView(list,0,address+i*256);
                ID3D12GraphicsCommandList_DrawInstanced(list,3,1,0,0);
            }
            barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
        }
        barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
        ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
    }
    D3D12_TEXTURE_COPY_LOCATION src = {0}, dst = {0};
    src.pResource = samples > 1 ? resolved : target; src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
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
    if (post_resolve_ui) samples = 1;
    unsigned covered = 0;
    for (unsigned i=0; i<samples; ++i) covered += !!(sample_mask & (1u << i));
    float weight = (float)covered / samples * (blend ? .5f : 1.f);
    int foreground = (int)(255.f * weight + .5f), background = 255-foreground;
    int bad = 0;
    for (unsigned y=0;y<16;++y) for(unsigned x=0;x<32;++x) {
        BYTE *pixel=mapped+y*256+x*4;
        int expected[4] = {x<16 ? foreground : 0, x>=16 ? foreground : 0, background, blend ? 255 : (int)(255.f*(1.f-.5f*(float)covered/samples)+.5f)};
        if(textured) {
            unsigned tx=(x%16)>=8,ty=y<8;
            const BYTE *texel=checker+(ty*2+tx)*4;
            for(unsigned c=0;c<3;++c)expected[c]=(int)(texel[c]*weight+(c==2?255.f*(1.f-weight):0.f)+.5f);
        }
        for(unsigned c=0;c<4;++c) if(abs((int)pixel[c]-expected[c])>2) {++bad;break;}
    }
    passed = !bad;
    printf("MSAA %s left=%u,%u,%u,%u right=%u,%u,%u,%u expectedRGB=%d,0,%d mismatches=%d %s\n", mode,
        left[0],left[1],left[2],left[3],right[0],right[1],right[2],right[3],foreground,background,bad, passed ? "PASS" : "FAIL");
    ID3D12Resource_Unmap(readback, 0, &no_read);
cleanup:
    if (event) CloseHandle(event);
    if (fence) ID3D12Fence_Release(fence);
    if (list) ID3D12GraphicsCommandList_Release(list);
    if (allocator) ID3D12CommandAllocator_Release(allocator);
    if (queue) ID3D12CommandQueue_Release(queue);
    if (rtv_heap) ID3D12DescriptorHeap_Release(rtv_heap);
    if (srv_heap) ID3D12DescriptorHeap_Release(srv_heap);
    if (texture) ID3D12Resource_Release(texture);
    if (target) ID3D12Resource_Release(target);
    if (resolved) ID3D12Resource_Release(resolved);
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
