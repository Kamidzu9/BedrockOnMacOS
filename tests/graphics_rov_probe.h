#include "graphics_rov_shaders.h"

static int probe_rov_pixels(ID3D12Device *device, HMODULE module,
                            unsigned samples) {
  ID3D12RootSignature *root = NULL;
  ID3D12PipelineState *pipeline = NULL;
  ID3D12CommandQueue *queue = NULL;
  ID3D12CommandAllocator *allocator = NULL;
  ID3D12GraphicsCommandList *list = NULL;
  ID3D12DescriptorHeap *heap = NULL;
  ID3D12Resource *image = NULL, *upload = NULL, *readback = NULL;
  ID3D12Fence *fence = NULL;
  ID3DBlob *blob = NULL, *error = NULL;
  HANDLE event = NULL;
  HRESULT hr = E_NOINTERFACE;
  int passed = 0;
#define ROV_CHECK(call)                                                        \
  do {                                                                         \
    hr = (call);                                                               \
    if (FAILED(hr)) {                                                          \
      printf("ROV samples=%u failed=%s hr=0x%08lx\n", samples, #call,          \
             (unsigned long)hr);                                               \
      goto cleanup;                                                            \
    }                                                                          \
  } while (0)
  D3D12_FEATURE_DATA_D3D12_OPTIONS options = {0};
  ROV_CHECK(ID3D12Device_CheckFeatureSupport(
      device, D3D12_FEATURE_D3D12_OPTIONS, &options, sizeof(options)));
  if (!options.ROVsSupported) {
    printf("ROV samples=%u unsupported\n", samples);
    goto cleanup;
  }
  serialize_root_fn serialize =
      (serialize_root_fn)GetProcAddress(module, "D3D12SerializeRootSignature");
  if (!serialize)
    goto cleanup;
  D3D12_DESCRIPTOR_RANGE range = {.RangeType = D3D12_DESCRIPTOR_RANGE_TYPE_UAV,
                                  .NumDescriptors = 1};
  D3D12_ROOT_PARAMETER parameters[2] = {0};
  parameters[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
  parameters[0].ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;
  parameters[0].DescriptorTable.NumDescriptorRanges = 1;
  parameters[0].DescriptorTable.pDescriptorRanges = &range;
  parameters[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
  parameters[1].ShaderVisibility = D3D12_SHADER_VISIBILITY_ALL;
  parameters[1].Constants.Num32BitValues = 8;
  D3D12_ROOT_SIGNATURE_DESC signature = {.NumParameters = 2,
                                         .pParameters = parameters};
  ROV_CHECK(serialize(&signature, D3D_ROOT_SIGNATURE_VERSION_1, &blob, &error));
  ROV_CHECK(ID3D12Device_CreateRootSignature(
      device, 0, ID3D10Blob_GetBufferPointer(blob),
      ID3D10Blob_GetBufferSize(blob), &IID_ID3D12RootSignature,
      (void **)&root));
  D3D12_GRAPHICS_PIPELINE_STATE_DESC pso = {0};
  pso.pRootSignature = root;
  pso.VS.pShaderBytecode = rov_vs_code_dxbc;
  pso.VS.BytecodeLength = sizeof(rov_vs_code_dxbc);
  pso.PS.pShaderBytecode =
      samples == 1 ? rov_ps_code_single_dxbc : rov_ps_code_sample_dxbc;
  pso.PS.BytecodeLength = samples == 1 ? sizeof(rov_ps_code_single_dxbc)
                                       : sizeof(rov_ps_code_sample_dxbc);
  pso.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
  pso.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
  pso.RasterizerState.DepthClipEnable = TRUE;
  pso.RasterizerState.MultisampleEnable = samples > 1;
  pso.NumRenderTargets = 1;
  pso.RTVFormats[0] = DXGI_FORMAT_R32_FLOAT;
  pso.BlendState.RenderTarget[0].RenderTargetWriteMask =
      D3D12_COLOR_WRITE_ENABLE_ALL;
  pso.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
  pso.SampleDesc.Count = samples;
  pso.SampleMask = UINT_MAX;
  pso.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_ALWAYS;
  pso.DepthStencilState.FrontFace.StencilFunc = D3D12_COMPARISON_FUNC_ALWAYS;
  pso.DepthStencilState.FrontFace.StencilFailOp =
      pso.DepthStencilState.FrontFace.StencilDepthFailOp =
          pso.DepthStencilState.FrontFace.StencilPassOp = D3D12_STENCIL_OP_KEEP;
  pso.DepthStencilState.BackFace = pso.DepthStencilState.FrontFace;
  ROV_CHECK(ID3D12Device_CreateGraphicsPipelineState(
      device, &pso, &IID_ID3D12PipelineState, (void **)&pipeline));
  D3D12_COMMAND_QUEUE_DESC queue_desc = {0};
  ROV_CHECK(ID3D12Device_CreateCommandQueue(
      device, &queue_desc, &IID_ID3D12CommandQueue, (void **)&queue));
  ROV_CHECK(ID3D12Device_CreateCommandAllocator(
      device, D3D12_COMMAND_LIST_TYPE_DIRECT, &IID_ID3D12CommandAllocator,
      (void **)&allocator));
  ROV_CHECK(ID3D12Device_CreateCommandList(
      device, 0, D3D12_COMMAND_LIST_TYPE_DIRECT, allocator, pipeline,
      &IID_ID3D12GraphicsCommandList, (void **)&list));
  D3D12_HEAP_PROPERTIES memory = {.Type = D3D12_HEAP_TYPE_DEFAULT};
  D3D12_RESOURCE_DESC texture = {
      .Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D,
      .Width = 32,
      .Height = 16,
      .DepthOrArraySize = samples,
      .MipLevels = 1,
      .Format = DXGI_FORMAT_R32_FLOAT,
      .SampleDesc = {1, 0},
      .Flags = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
  ROV_CHECK(ID3D12Device_CreateCommittedResource(
      device, &memory, D3D12_HEAP_FLAG_NONE, &texture,
      D3D12_RESOURCE_STATE_COPY_DEST, NULL, &IID_ID3D12Resource,
      (void **)&image));
  D3D12_RESOURCE_DESC buffer = {.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER,
                                .Width = 4096 * samples,
                                .Height = 1,
                                .DepthOrArraySize = 1,
                                .MipLevels = 1,
                                .SampleDesc = {1, 0},
                                .Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
  memory.Type = D3D12_HEAP_TYPE_UPLOAD;
  ROV_CHECK(ID3D12Device_CreateCommittedResource(
      device, &memory, D3D12_HEAP_FLAG_NONE, &buffer,
      D3D12_RESOURCE_STATE_GENERIC_READ, NULL, &IID_ID3D12Resource,
      (void **)&upload));
  memory.Type = D3D12_HEAP_TYPE_READBACK;
  ROV_CHECK(ID3D12Device_CreateCommittedResource(
      device, &memory, D3D12_HEAP_FLAG_NONE, &buffer,
      D3D12_RESOURCE_STATE_COPY_DEST, NULL, &IID_ID3D12Resource,
      (void **)&readback));
  D3D12_RANGE no_read = {0, 0};
  BYTE *mapped = NULL;
  ROV_CHECK(ID3D12Resource_Map(upload, 0, &no_read, (void **)&mapped));
  memset(mapped, 0, 4096 * samples);
  ID3D12Resource_Unmap(upload, 0, NULL);
  for (unsigned i = 0; i < samples; ++i) {
    D3D12_TEXTURE_COPY_LOCATION dst = {
        .pResource = image,
        .Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX,
        .SubresourceIndex = i};
    D3D12_TEXTURE_COPY_LOCATION src = {
        .pResource = upload,
        .Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT,
        .PlacedFootprint = {.Offset = 4096 * i,
                            .Footprint = {.Format = DXGI_FORMAT_R32_FLOAT,
                                          .Width = 32,
                                          .Height = 16,
                                          .Depth = 1,
                                          .RowPitch = 256}}};
    ID3D12GraphicsCommandList_CopyTextureRegion(list, &dst, 0, 0, 0, &src,
                                                NULL);
  }
  D3D12_RESOURCE_BARRIER barrier = {
      .Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION,
      .Transition = {.pResource = image,
                     .Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES,
                     .StateBefore = D3D12_RESOURCE_STATE_COPY_DEST,
                     .StateAfter = D3D12_RESOURCE_STATE_UNORDERED_ACCESS}};
  ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
  D3D12_DESCRIPTOR_HEAP_DESC heap_desc = {
      .Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,
      .NumDescriptors = 1,
      .Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
  ROV_CHECK(ID3D12Device_CreateDescriptorHeap(
      device, &heap_desc, &IID_ID3D12DescriptorHeap, (void **)&heap));
  D3D12_CPU_DESCRIPTOR_HANDLE cpu;
  D3D12_GPU_DESCRIPTOR_HANDLE gpu;
  heap->lpVtbl->GetCPUDescriptorHandleForHeapStart(heap, &cpu);
  heap->lpVtbl->GetGPUDescriptorHandleForHeapStart(heap, &gpu);
  D3D12_UNORDERED_ACCESS_VIEW_DESC uav = {
      .Format = DXGI_FORMAT_R32_FLOAT,
      .ViewDimension = samples == 1 ? D3D12_UAV_DIMENSION_TEXTURE2D
                                    : D3D12_UAV_DIMENSION_TEXTURE2DARRAY};
  if (samples > 1)
    uav.Texture2DArray.ArraySize = samples;
  ID3D12Device_CreateUnorderedAccessView(device, image, NULL, &uav, cpu);
  ID3D12GraphicsCommandList_SetDescriptorHeaps(list, 1, &heap);
  ID3D12GraphicsCommandList_SetGraphicsRootSignature(list, root);
  ID3D12GraphicsCommandList_SetGraphicsRootDescriptorTable(list, 0, gpu);
  D3D12_VIEWPORT viewport = {0, 0, 32, 16, 0, 1};
  D3D12_RECT scissor = {0, 0, 32, 16};
  ID3D12GraphicsCommandList_RSSetViewports(list, 1, &viewport);
  ID3D12GraphicsCommandList_RSSetScissorRects(list, 1, &scissor);
  ID3D12GraphicsCommandList_IASetPrimitiveTopology(
      list, D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
  ID3D12GraphicsCommandList_OMSetRenderTargets(list, 0, NULL, FALSE, NULL);
  float constants[8] = {0, 0, 32, 16, 2, 1, 1.0f / 32, 1.0f / 16};
  ID3D12GraphicsCommandList_SetGraphicsRoot32BitConstants(list, 1, 8, constants,
                                                          0);
  ID3D12GraphicsCommandList_DrawInstanced(list, 4, 8, 0, 0);
  constants[4] = 1;
  constants[5] = -1;
  ID3D12GraphicsCommandList_SetGraphicsRoot32BitConstants(list, 1, 8, constants,
                                                          0);
  ID3D12GraphicsCommandList_DrawInstanced(list, 4, 8, 0, 0);
  barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
  barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
  ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
  for (unsigned i = 0; i < samples; ++i) {
    D3D12_TEXTURE_COPY_LOCATION src = {
        .pResource = image,
        .Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX,
        .SubresourceIndex = i};
    D3D12_TEXTURE_COPY_LOCATION dst = {
        .pResource = readback,
        .Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT,
        .PlacedFootprint = {.Offset = 4096 * i,
                            .Footprint = {.Format = DXGI_FORMAT_R32_FLOAT,
                                          .Width = 32,
                                          .Height = 16,
                                          .Depth = 1,
                                          .RowPitch = 256}}};
    ID3D12GraphicsCommandList_CopyTextureRegion(list, &dst, 0, 0, 0, &src,
                                                NULL);
  }
  ROV_CHECK(ID3D12GraphicsCommandList_Close(list));
  ID3D12CommandList *commands[] = {(ID3D12CommandList *)list};
  ID3D12CommandQueue_ExecuteCommandLists(queue, 1, commands);
  ROV_CHECK(ID3D12Device_CreateFence(device, 0, D3D12_FENCE_FLAG_NONE,
                                     &IID_ID3D12Fence, (void **)&fence));
  event = CreateEventA(NULL, FALSE, FALSE, NULL);
  if (!event)
    goto cleanup;
  ROV_CHECK(ID3D12CommandQueue_Signal(queue, fence, 1));
  ROV_CHECK(ID3D12Fence_SetEventOnCompletion(fence, 1, event));
  if (WaitForSingleObject(event, 30000) != WAIT_OBJECT_0)
    goto cleanup;
  D3D12_RANGE read_range = {0, 4096 * samples};
  ROV_CHECK(ID3D12Resource_Map(readback, 0, &read_range, (void **)&mapped));
  unsigned bad = 0;
  for (unsigned i = 0; i < samples; ++i)
    for (unsigned y = 0; y < 16; ++y)
      for (unsigned x = 0; x < 32; ++x) {
        float value;
        memcpy(&value, mapped + i * 4096 + y * 256 + x * 4, 4);
        if (value != 247) {
          if (!bad)
            printf("ROV first_error layer=%u x=%u y=%u value=%f\n", i, x, y,
                   value);
          bad++;
        }
      }
  ID3D12Resource_Unmap(readback, 0, &no_read);
  passed = !bad;
  printf("ROV samples=%u checked=%u expected=247 mismatches=%u %s\n", samples,
         samples * 512, bad, passed ? "PASS" : "FAIL");
cleanup:
  if (event)
    CloseHandle(event);
  if (fence)
    ID3D12Fence_Release(fence);
  if (list)
    ID3D12GraphicsCommandList_Release(list);
  if (allocator)
    ID3D12CommandAllocator_Release(allocator);
  if (queue)
    ID3D12CommandQueue_Release(queue);
  if (heap)
    ID3D12DescriptorHeap_Release(heap);
  if (image)
    ID3D12Resource_Release(image);
  if (upload)
    ID3D12Resource_Release(upload);
  if (readback)
    ID3D12Resource_Release(readback);
  if (pipeline)
    ID3D12PipelineState_Release(pipeline);
  if (root)
    ID3D12RootSignature_Release(root);
  if (blob)
    ID3D10Blob_Release(blob);
  if (error)
    ID3D10Blob_Release(error);
#undef ROV_CHECK
  return passed;
}
