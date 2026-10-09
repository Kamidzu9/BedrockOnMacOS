#ifdef DRAW_INDEXED
#define ACTION_TOKEN VK_INDIRECT_COMMANDS_TOKEN_TYPE_DRAW_INDEXED_EXT
#define STREAM_STRIDE 32
#else
#define ACTION_TOKEN VK_INDIRECT_COMMANDS_TOKEN_TYPE_DRAW_EXT
#define STREAM_STRIDE 24
#endif
#ifdef DRAW_VERTEX_BUFFER
#undef STREAM_STRIDE
#define STREAM_STRIDE 48
#define ACTION_OFFSET 24
#define PUSH_SIZE 64
#define MAX_COUNT_CASE 5
#else
#define ACTION_OFFSET 8
#define PUSH_SIZE 40
#define MAX_COUNT_CASE 3
#endif
#ifdef DRAW_INDEX_BINDING
#undef STREAM_STRIDE
#undef ACTION_OFFSET
#undef PUSH_SIZE
#undef MAX_COUNT_CASE
#ifdef DRAW_VERTEX_BUFFER
#define STREAM_STRIDE 64
#define ACTION_OFFSET 40
#define PUSH_SIZE 80
#else
#define STREAM_STRIDE 48
#define ACTION_OFFSET 24
#define PUSH_SIZE 64
#endif
#define MAX_COUNT_CASE 7
#endif
#ifdef DGC_EXECUTION_SET
#undef STREAM_STRIDE
#undef ACTION_OFFSET
#undef MAX_COUNT_CASE
#define MAX_COUNT_CASE 7
#ifdef DRAW_INDEX_BINDING
#ifdef DRAW_VERTEX_BUFFER
#define STREAM_STRIDE 72
#define ACTION_OFFSET 48
#else
#define STREAM_STRIDE 56
#define ACTION_OFFSET 32
#endif
#elif defined(DRAW_VERTEX_BUFFER)
#define STREAM_STRIDE 56
#define ACTION_OFFSET 32
#elif defined(DRAW_INDEXED)
#define STREAM_STRIDE 40
#define ACTION_OFFSET 16
#else
#define STREAM_STRIDE 32
#define ACTION_OFFSET 16
#endif
#endif
#ifdef DGC_EXECUTION_SET
#define STATE_OFFSET 8
#else
#define STATE_OFFSET 0
#endif
#undef MAX_COUNT_CASE
#define MAX_COUNT_CASE 7
#define FETCH_PUSH_SIZE (PUSH_SIZE + 8)
#define main texel_probe_unused_main
#include "kosmickrisp_texel_probe.c"
#undef main
#ifdef DGC_TESSELLATION
#define DGC_BASE_GRAPHICS_STAGES (VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_TESSELLATION_CONTROL_BIT | VK_SHADER_STAGE_TESSELLATION_EVALUATION_BIT | VK_SHADER_STAGE_FRAGMENT_BIT)
#else
#define DGC_BASE_GRAPHICS_STAGES (VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT)
#endif
#ifdef DGC_GEOMETRY
#define DGC_PIPELINE_STAGES (DGC_BASE_GRAPHICS_STAGES | VK_SHADER_STAGE_GEOMETRY_BIT)
#else
#define DGC_PIPELINE_STAGES DGC_BASE_GRAPHICS_STAGES
#endif
#ifdef DGC_ALL_GRAPHICS
#define DGC_GRAPHICS_STAGES VK_SHADER_STAGE_ALL_GRAPHICS
#else
#define DGC_GRAPHICS_STAGES DGC_PIPELINE_STAGES
#endif

#ifdef DGC_GEOMETRY_LAYERS
#define PROBE_LAYERS 2
#define PROBE_VIEW_TYPE VK_IMAGE_VIEW_TYPE_2D_ARRAY
#else
#define PROBE_LAYERS 1
#define PROBE_VIEW_TYPE VK_IMAGE_VIEW_TYPE_2D
#endif


#include "kosmickrisp_sparse_fetch_helpers.h"

static uint64_t buffer_address(VkDevice device, VkBuffer buffer) {
    VkBufferDeviceAddressInfo info = {.sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, .buffer = buffer};
    return vkGetBufferDeviceAddress(device, &info);
}

static VkShaderModule shader_module(VkDevice device, const char *directory, const char *name) {
    char path[4096]; snprintf(path, sizeof(path), "%s/%s.spv", directory, name);
    FILE *file = fopen(path, "rb"); if (!file) exit(1);
    fseek(file, 0, SEEK_END); long size = ftell(file); rewind(file);
    uint32_t *code = malloc((size_t)size);
    if (fread(code, 1, (size_t)size, file) != (size_t)size) exit(1);
    fclose(file);
    VkShaderModuleCreateInfo info = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = (size_t)size, .pCode = code};
    VkShaderModule module; CHECK(vkCreateShaderModule(device, &info, NULL, &module)); free(code); return module;
}
#ifdef DRAW_VERTEX_BUFFER
static void write_position(uint8_t *dst, const float position[2]) {
#if defined(VERTEX_HALF)
    uint16_t values[2]={position[0]<0?0xbc00:0x3c00,position[1]<0?0xbc00:0x3c00};
    memcpy(dst,values,sizeof(values));
#elif defined(VERTEX_SNORM16)
    int16_t values[2]={position[0]<0?-32767:32767,position[1]<0?-32767:32767};
    memcpy(dst,values,sizeof(values));
#elif defined(VERTEX_SNORM8)
    int8_t values[2]={position[0]<0?-127:127,position[1]<0?-127:127};
    memcpy(dst,values,sizeof(values));
#else
    memcpy(dst,position,8);
#endif
}
#endif
static VkPipeline graphics_pipeline(VkDevice device, VkPipelineLayout layout, const char *directory, const char *fragment_name) {
    VkShaderModule vertex = shader_module(device, directory, "dgc-vertex");
    VkShaderModule fragment = shader_module(device, directory, fragment_name);
#ifdef DGC_TESSELLATION
    VkShaderModule control=shader_module(device,directory,"dgc-tess-control");
    VkShaderModule evaluation=shader_module(device,directory,"dgc-tess-eval");
#endif
#ifdef DGC_GEOMETRY
    VkShaderModule geometry=shader_module(device,directory,"dgc-geometry");
#endif
    VkPipelineShaderStageCreateInfo stages[] = {
        {.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,.stage=VK_SHADER_STAGE_VERTEX_BIT,.module=vertex,.pName="main"},
        {.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,.stage=VK_SHADER_STAGE_FRAGMENT_BIT,.module=fragment,.pName="main"}
#ifdef DGC_TESSELLATION
        ,{.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,.stage=VK_SHADER_STAGE_TESSELLATION_CONTROL_BIT,.module=control,.pName="main"}
        ,{.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,.stage=VK_SHADER_STAGE_TESSELLATION_EVALUATION_BIT,.module=evaluation,.pName="main"}
#endif
#ifdef DGC_GEOMETRY
        ,{.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,.stage=VK_SHADER_STAGE_GEOMETRY_BIT,.module=geometry,.pName="main"}
#endif
    };
    VkPipelineVertexInputStateCreateInfo vi = {.sType=VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
#ifdef DRAW_VERTEX_BUFFER
    VkVertexInputBindingDescription vb_binding={.binding=0,.stride=16,.inputRate=VK_VERTEX_INPUT_RATE_VERTEX};
    VkVertexInputAttributeDescription vb_attribute={.location=0,.binding=0,.format=
#if defined(VERTEX_HALF)
    VK_FORMAT_R16G16_SFLOAT
#elif defined(VERTEX_SNORM16)
    VK_FORMAT_R16G16_SNORM
#elif defined(VERTEX_SNORM8)
    VK_FORMAT_R8G8_SNORM
#else
    VK_FORMAT_R32G32_SFLOAT
#endif
    ,.offset=8};
    vi.vertexBindingDescriptionCount=1; vi.pVertexBindingDescriptions=&vb_binding;
    vi.vertexAttributeDescriptionCount=1; vi.pVertexAttributeDescriptions=&vb_attribute;
#endif
    VkPipelineInputAssemblyStateCreateInfo ia = {.sType=VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
#ifdef DGC_TESSELLATION
    ia.topology=VK_PRIMITIVE_TOPOLOGY_PATCH_LIST;
    VkPipelineTessellationStateCreateInfo tessellation={.sType=VK_STRUCTURE_TYPE_PIPELINE_TESSELLATION_STATE_CREATE_INFO,.patchControlPoints=3};
#endif
    VkViewport viewport = {0,0,32,16,0,1}; VkRect2D scissor = {{0,0},{32,16}};
    VkPipelineViewportStateCreateInfo vp = {.sType=VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,.viewportCount=1,.pViewports=&viewport,.scissorCount=1,.pScissors=&scissor};
    VkPipelineRasterizationStateCreateInfo rs = {.sType=VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,.polygonMode=VK_POLYGON_MODE_FILL,.cullMode=VK_CULL_MODE_NONE,.lineWidth=1};
    VkPipelineMultisampleStateCreateInfo ms = {.sType=VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT};
    VkPipelineColorBlendAttachmentState attachment = {.colorWriteMask=15};
    VkPipelineColorBlendStateCreateInfo cb = {.sType=VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,.attachmentCount=1,.pAttachments=&attachment};
    VkFormat format=VK_FORMAT_R8G8B8A8_UNORM;
    VkPipelineRenderingCreateInfo rendering = {.sType=VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO,.colorAttachmentCount=1,.pColorAttachmentFormats=&format};
    VkGraphicsPipelineCreateInfo info = {.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,.pNext=&rendering,.stageCount=sizeof(stages)/sizeof(stages[0]),.pStages=stages,
        .pVertexInputState=&vi,.pInputAssemblyState=&ia,.pViewportState=&vp,.pRasterizationState=&rs,.pMultisampleState=&ms,.pColorBlendState=&cb,.layout=layout};
#ifdef DGC_TESSELLATION
    info.pTessellationState=&tessellation;
#endif
#ifdef DRAW_VERTEX_BUFFER
    VkDynamicState dynamic_state=VK_DYNAMIC_STATE_VERTEX_INPUT_BINDING_STRIDE;
    VkPipelineDynamicStateCreateInfo dynamic={.sType=VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO,.dynamicStateCount=1,.pDynamicStates=&dynamic_state};
    info.pDynamicState=&dynamic;
#endif
#ifdef DGC_EXECUTION_SET
    VkPipelineCreateFlags2CreateInfoKHR indirect_flags={
        .sType=VK_STRUCTURE_TYPE_PIPELINE_CREATE_FLAGS_2_CREATE_INFO_KHR,.flags=VK_PIPELINE_CREATE_2_INDIRECT_BINDABLE_BIT_EXT};
    rendering.pNext=&indirect_flags;
#endif
    VkPipeline pipeline;
    VkResult result=vkCreateGraphicsPipelines(device,VK_NULL_HANDLE,1,&info,NULL,&pipeline);
#ifndef DGC_GEOMETRY_STORE
    CHECK(result);
#else
    if (result!=VK_ERROR_FEATURE_NOT_PRESENT) {
        fprintf(stderr,"Side-effecting geometry shader returned %d\n",result);
        exit(1);
    }
    pipeline=VK_NULL_HANDLE;
#endif
    vkDestroyShaderModule(device,vertex,NULL); vkDestroyShaderModule(device,fragment,NULL);
#ifdef DGC_TESSELLATION
    vkDestroyShaderModule(device,control,NULL); vkDestroyShaderModule(device,evaluation,NULL);
#endif
#ifdef DGC_GEOMETRY
    vkDestroyShaderModule(device,geometry,NULL);
#endif
    return pipeline;
}
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc != 2) return 1;
    const char *extension = VK_KHR_PORTABILITY_ENUMERATION_EXTENSION_NAME;
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_3};
    VkInstanceCreateInfo instance_info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .flags = VK_INSTANCE_CREATE_ENUMERATE_PORTABILITY_BIT_KHR, .pApplicationInfo = &app,
        .enabledExtensionCount = 1, .ppEnabledExtensionNames = &extension};
    VkInstance instance;
    CHECK(vkCreateInstance(&instance_info, NULL, &instance));
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(gpu, &properties);
    printf("DGC GPU %s\n", properties.deviceName);
    float priority = 1;
    VkDeviceQueueCreateInfo queue_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = 0, .queueCount = 1, .pQueuePriorities = &priority};
    VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT dgc_feature = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DEVICE_GENERATED_COMMANDS_FEATURES_EXT, .deviceGeneratedCommands = VK_TRUE};
    VkPhysicalDeviceMaintenance5FeaturesKHR maintenance5 = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_5_FEATURES_KHR, .maintenance5=VK_TRUE, .pNext=&dgc_feature};
    VkPhysicalDeviceVulkan11Features features11={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES,.pNext=&maintenance5,.shaderDrawParameters=VK_TRUE};
    VkPhysicalDeviceVulkan12Features features12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
        .pNext = &features11, .bufferDeviceAddress = VK_TRUE, .drawIndirectCount=VK_TRUE};
    VkPhysicalDeviceVulkan13Features features13 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES,
        .pNext = &features12, .synchronization2 = VK_TRUE, .dynamicRendering = VK_TRUE};
    VkPhysicalDeviceFeatures features = {.shaderInt64 = VK_TRUE,.robustBufferAccess=VK_TRUE,.multiDrawIndirect=VK_TRUE};
#if defined(DGC_TESSELLATION) || defined(DGC_ALL_GRAPHICS)
    features.tessellationShader=VK_TRUE;
#endif
    VkPhysicalDeviceConditionalRenderingFeaturesEXT conditional_feature={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_CONDITIONAL_RENDERING_FEATURES_EXT,.conditionalRendering=VK_TRUE};
    const char *extensions[] = {VK_EXT_CONDITIONAL_RENDERING_EXTENSION_NAME,VK_EXT_DEVICE_GENERATED_COMMANDS_EXTENSION_NAME, VK_KHR_MAINTENANCE_5_EXTENSION_NAME,VK_EXT_ROBUSTNESS_2_EXTENSION_NAME
#ifdef UINT8_INDEX_MODE
        ,VK_KHR_INDEX_TYPE_UINT8_EXTENSION_NAME
#endif
    };
    VkPhysicalDeviceRobustness2FeaturesEXT robust={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ROBUSTNESS_2_FEATURES_EXT,.robustBufferAccess2=VK_TRUE};
    dgc_feature.pNext=&robust; robust.pNext=&conditional_feature;
#ifdef UINT8_INDEX_MODE
    VkPhysicalDeviceIndexTypeUint8FeaturesKHR index8={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_INDEX_TYPE_UINT8_FEATURES_KHR,.indexTypeUint8=VK_TRUE};
    robust.pNext=&index8; index8.pNext=&conditional_feature;
#endif
#if defined(DGC_GEOMETRY) || defined(DGC_ALL_GRAPHICS)
    features.geometryShader=VK_TRUE;
#ifdef DGC_GEOMETRY_POINTS
    features.shaderTessellationAndGeometryPointSize=VK_TRUE;
#endif
#ifdef DGC_GEOMETRY_STORE
    features.vertexPipelineStoresAndAtomics=VK_TRUE;
#endif
#endif
    VkDeviceCreateInfo device_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &features13,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info, .pEnabledFeatures = &features,
        .enabledExtensionCount = sizeof(extensions)/sizeof(extensions[0]), .ppEnabledExtensionNames = extensions};
    VkDevice device;
    CHECK(vkCreateDevice(gpu, &device_info, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, 0, 0, &queue);
#define PROC(name) PFN_vk##name name = (PFN_vk##name)vkGetDeviceProcAddr(device, "vk" #name); if (!name) { fprintf(stderr, "Missing vk" #name "\n"); return 1; }
#ifdef DGC_EXECUTION_SET
    PROC(CreateIndirectExecutionSetEXT);
    PROC(DestroyIndirectExecutionSetEXT);
    PROC(UpdateIndirectExecutionSetPipelineEXT);
#endif
    PROC(CreateIndirectCommandsLayoutEXT);
    PROC(DestroyIndirectCommandsLayoutEXT);
    PROC(GetGeneratedCommandsMemoryRequirementsEXT);
    PROC(CmdPreprocessGeneratedCommandsEXT);
    PROC(CmdExecuteGeneratedCommandsEXT);
    PROC(CmdBeginConditionalRenderingEXT);
    PROC(CmdEndConditionalRenderingEXT);
    VkDescriptorSetLayoutBinding binding = {.binding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
        .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo set_layout_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 1, .pBindings = &binding};
    VkDescriptorSetLayout set_layout;
    CHECK(vkCreateDescriptorSetLayout(device, &set_layout_info, NULL, &set_layout));
    VkPushConstantRange push = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT | DGC_GRAPHICS_STAGES, .offset = 0, .size = FETCH_PUSH_SIZE};
    VkPipelineLayoutCreateInfo layout_info = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = &set_layout, .pushConstantRangeCount = 1, .pPushConstantRanges = &push};
    VkPipelineLayout layout;
    CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
    VkPipeline producer = make_pipeline(device, layout, argv[1], "dgc-producer");
    VkPipeline consumer = graphics_pipeline(device, layout, argv[1], "dgc-fragment");
#ifdef DGC_GEOMETRY_STORE
    vkDestroyPipeline(device,producer,NULL);
    vkDestroyDescriptorSetLayout(device,set_layout,NULL);
    vkDestroyPipelineLayout(device,layout,NULL);
    vkDestroyDevice(device,NULL);
    vkDestroyInstance(instance,NULL);
    printf("Side-effecting geometry shader rejected PASS\n");
    return 0;
#endif
    VkIndirectExecutionSetEXT execution_set=VK_NULL_HANDLE;
#ifdef DGC_EXECUTION_SET
    VkPipeline alternative = graphics_pipeline(device,layout,argv[1],"dgc-fragment-alternative");
    VkIndirectExecutionSetPipelineInfoEXT set_pipeline={
        .sType=VK_STRUCTURE_TYPE_INDIRECT_EXECUTION_SET_PIPELINE_INFO_EXT,
        .initialPipeline=consumer,.maxPipelineCount=4};
    VkIndirectExecutionSetCreateInfoEXT set_create={
        .sType=VK_STRUCTURE_TYPE_INDIRECT_EXECUTION_SET_CREATE_INFO_EXT,
        .type=VK_INDIRECT_EXECUTION_SET_INFO_TYPE_PIPELINES_EXT,.info.pPipelineInfo=&set_pipeline};
    CHECK(CreateIndirectExecutionSetEXT(device,&set_create,NULL,&execution_set));
    VkWriteIndirectExecutionSetPipelineEXT set_write={
        .sType=VK_STRUCTURE_TYPE_WRITE_INDIRECT_EXECUTION_SET_PIPELINE_EXT,.index=3,.pipeline=alternative};
    UpdateIndirectExecutionSetPipelineEXT(device,execution_set,1,&set_write);
    VkIndirectCommandsExecutionSetTokenEXT execution_token={
        .type=VK_INDIRECT_EXECUTION_SET_INFO_TYPE_PIPELINES_EXT,.shaderStages=DGC_PIPELINE_STAGES};
#endif
    VkIndirectCommandsPushConstantTokenEXT pc_token = {.updateRange = {.stageFlags = DGC_GRAPHICS_STAGES, .offset = 0, .size = 8}};
#ifdef DRAW_VERTEX_BUFFER
    VkIndirectCommandsVertexBufferTokenEXT vb_token={.vertexBindingUnit=0};
#endif
#ifdef DRAW_INDEX_BINDING
    VkIndirectCommandsIndexBufferTokenEXT ib_token={.mode=
#ifdef DXGI_INDEX_MODE
        VK_INDIRECT_COMMANDS_INPUT_MODE_DXGI_INDEX_BUFFER_EXT
#else
        VK_INDIRECT_COMMANDS_INPUT_MODE_VULKAN_INDEX_BUFFER_EXT
#endif
    };
#endif
    VkIndirectCommandsLayoutTokenEXT tokens[] = {
#ifdef DGC_EXECUTION_SET
        {.sType=VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,
         .type=VK_INDIRECT_COMMANDS_TOKEN_TYPE_EXECUTION_SET_EXT,
         .offset=0,.data.pExecutionSet=&execution_token},
#endif
        {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT, .type = VK_INDIRECT_COMMANDS_TOKEN_TYPE_PUSH_CONSTANT_EXT,
         .offset = STATE_OFFSET, .data.pPushConstant = &pc_token},
#ifdef DRAW_VERTEX_BUFFER
        {.sType=VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,.type=VK_INDIRECT_COMMANDS_TOKEN_TYPE_VERTEX_BUFFER_EXT,
         .offset=8+STATE_OFFSET,.data.pVertexBuffer=&vb_token},
#endif
#ifdef DRAW_INDEX_BINDING
        {.sType=VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,.type=VK_INDIRECT_COMMANDS_TOKEN_TYPE_INDEX_BUFFER_EXT,
         .offset=ACTION_OFFSET-16,.data.pIndexBuffer=&ib_token},
#endif
        {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT, .type = ACTION_TOKEN, .offset = ACTION_OFFSET}};
    VkIndirectCommandsLayoutCreateInfoEXT indirect_layout_info = {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_CREATE_INFO_EXT,
        .shaderStages = DGC_GRAPHICS_STAGES, .indirectStride = STREAM_STRIDE, .pipelineLayout = layout,
        .tokenCount = sizeof(tokens)/sizeof(tokens[0]), .pTokens = tokens};
    VkIndirectCommandsLayoutEXT indirect_layout;
    CHECK(CreateIndirectCommandsLayoutEXT(device, &indirect_layout_info, NULL, &indirect_layout));
    VkIndirectCommandsLayoutEXT explicit_layout;
    indirect_layout_info.flags = VK_INDIRECT_COMMANDS_LAYOUT_USAGE_EXPLICIT_PREPROCESS_BIT_EXT;
    CHECK(CreateIndirectCommandsLayoutEXT(device, &indirect_layout_info, NULL, &explicit_layout));
    VkGeneratedCommandsPipelineInfoEXT pipeline_info = {.sType=VK_STRUCTURE_TYPE_GENERATED_COMMANDS_PIPELINE_INFO_EXT, .pipeline=consumer};
    VkGeneratedCommandsMemoryRequirementsInfoEXT memory_info = {.sType = VK_STRUCTURE_TYPE_GENERATED_COMMANDS_MEMORY_REQUIREMENTS_INFO_EXT, .pNext=execution_set ? NULL : &pipeline_info, .indirectExecutionSet=execution_set,
        .indirectCommandsLayout = indirect_layout, .maxSequenceCount = 2, .maxDrawCount = 1};
    VkMemoryRequirements2 memory = {.sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2};
    GetGeneratedCommandsMemoryRequirementsEXT(device, &memory_info, &memory);
    printf("DGC preprocess size=%llu alignment=%llu\n", (unsigned long long)memory.memoryRequirements.size,
           (unsigned long long)memory.memoryRequirements.alignment);
    VkBufferUsageFlags address_usage = VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT | VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    struct allocation stream = make_buffer_size(gpu, device, address_usage | VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT | VK_BUFFER_USAGE_CONDITIONAL_RENDERING_BIT_EXT | VK_BUFFER_USAGE_TRANSFER_DST_BIT, 3*65536);
    struct sparse_fetch_input stream_input=fetch_input(device,address_usage|VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT|VK_BUFFER_USAGE_CONDITIONAL_RENDERING_BIT_EXT|VK_BUFFER_USAGE_TRANSFER_DST_BIT,65536-16);
    struct allocation cbv = make_buffer_size(gpu, device, address_usage,
#ifdef SPARSE_STAGE_BUFFERS
    3*65536
#else
    256
#endif
    );
    struct allocation sequences = make_buffer_size(gpu, device, address_usage | VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT,3*65536);
    struct sparse_fetch_input count_input=fetch_input(device,address_usage|VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT,65536-4);
    struct allocation preprocess = make_buffer_size(gpu, device, address_usage | 0x80000000u, memory.memoryRequirements.size);
    struct allocation output = make_buffer_size(gpu, device, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT, 32*16*4*PROBE_LAYERS);
    VkImageCreateInfo image_info = {.sType=VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,.imageType=VK_IMAGE_TYPE_2D,
        .format=VK_FORMAT_R8G8B8A8_UNORM,.extent={32,16,1},.mipLevels=1,.arrayLayers=PROBE_LAYERS,.samples=VK_SAMPLE_COUNT_1_BIT,
        .tiling=VK_IMAGE_TILING_OPTIMAL,.usage=VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT};
    VkImage image; CHECK(vkCreateImage(device,&image_info,NULL,&image));
    VkMemoryRequirements image_req; vkGetImageMemoryRequirements(device,image,&image_req);
    uint32_t type=0; while (!(image_req.memoryTypeBits & (1u<<type))) type++;
    VkMemoryAllocateInfo image_alloc={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=image_req.size,.memoryTypeIndex=type};
    VkDeviceMemory image_memory; CHECK(vkAllocateMemory(device,&image_alloc,NULL,&image_memory)); CHECK(vkBindImageMemory(device,image,image_memory,0));
    VkImageViewCreateInfo view_info={.sType=VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,.image=image,.viewType=PROBE_VIEW_TYPE,.format=image_info.format,
        .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,PROBE_LAYERS}};
    VkImageView view; CHECK(vkCreateImageView(device,&view_info,NULL,&view));
#ifdef DRAW_INDEXED
    struct allocation indices=make_buffer_size(gpu,device,VK_BUFFER_USAGE_INDEX_BUFFER_BIT|address_usage,3*65536);
    struct sparse_fetch_input index_input=fetch_input(device,VK_BUFFER_USAGE_INDEX_BUFFER_BIT|address_usage,65536-4);
#ifdef FETCH_INDEX32
    uint32_t index_data[6]={0};
    VkIndexType fetch_type=VK_INDEX_TYPE_UINT32;
#elif defined(FETCH_INDEX8)
    uint8_t index_data[6]={0};
    VkIndexType fetch_type=VK_INDEX_TYPE_UINT8_KHR;
#else
    uint16_t index_data[6]={0};
    VkIndexType fetch_type=VK_INDEX_TYPE_UINT16;
#endif
#endif
#ifdef DRAW_VERTEX_BUFFER
    struct allocation vertices=make_buffer_size(gpu,device,address_usage|VK_BUFFER_USAGE_VERTEX_BUFFER_BIT,
#ifdef SPARSE_VERTEX_BUFFER
    3*65536
#else
    1024
#endif
    );
    const float positions[][2]={{-1,-1},{1,-1},{-1,1},{-1,1},{1,-1},{1,1}};
    for (unsigned v=0;v<6;v++) write_position((uint8_t *)vertices.data+640+v*16+8,positions[v]);
    VkBuffer vertex_buffer=vertices.buffer;
    uint64_t vertex_address=buffer_address(device,vertex_buffer);
    VkDeviceSize vertex_offset=0;
#ifdef SPARSE_VERTEX_BUFFER
    VkBufferCreateInfo sparse_create={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .flags=VK_BUFFER_CREATE_SPARSE_BINDING_BIT|VK_BUFFER_CREATE_SPARSE_RESIDENCY_BIT|VK_BUFFER_CREATE_SPARSE_ALIASED_BIT,
        .size=3*65536,.usage=address_usage|VK_BUFFER_USAGE_VERTEX_BUFFER_BIT};
    CHECK(vkCreateBuffer(device,&sparse_create,NULL,&vertex_buffer));
    vertex_offset=65536-12;
    vertex_address=buffer_address(device,vertex_buffer)+vertex_offset;
#endif
#endif
    uint64_t cbv_address = buffer_address(device, cbv.buffer);
#ifdef SPARSE_STAGE_BUFFERS
    VkBuffer cbv_buffer;
    VkBufferCreateInfo cbv_create={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .flags=VK_BUFFER_CREATE_SPARSE_BINDING_BIT|VK_BUFFER_CREATE_SPARSE_RESIDENCY_BIT|VK_BUFFER_CREATE_SPARSE_ALIASED_BIT,
        .size=3*65536,.usage=address_usage};
    CHECK(vkCreateBuffer(device,&cbv_create,NULL,&cbv_buffer));
    cbv_address=buffer_address(device,cbv_buffer)+65536-16;
#endif
    float cbv_data[] = {1,0,0,1, .5f,1,-.5f,0, 0,1,0,1, .5f,1,.5f,0, 0,0,1,1, .125f,.25f,0,0};
    memcpy(cbv.data,cbv_data,sizeof(cbv_data));
#ifdef DGC_EXECUTION_ORDER
    const float overlap_transform[]={1,1,0,0};
    memcpy(cbv.data+4,overlap_transform,sizeof(overlap_transform));
    memcpy(cbv.data+12,overlap_transform,sizeof(overlap_transform));
#endif
    VkDescriptorPoolSize pool_size = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
    VkDescriptorPoolCreateInfo pool_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &pool_size};
    VkDescriptorPool pool;
    CHECK(vkCreateDescriptorPool(device, &pool_info, NULL, &pool));
    VkDescriptorSetAllocateInfo set_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = pool, .descriptorSetCount = 1, .pSetLayouts = &set_layout};
    VkDescriptorSet set;
    CHECK(vkAllocateDescriptorSets(device, &set_info, &set));
    VkDescriptorBufferInfo output_info = {.buffer = output.buffer, .offset = 0, .range = 256};
    VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set,
        .dstBinding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 1, .pBufferInfo = &output_info};
    vkUpdateDescriptorSets(device, 1, &write, 0, NULL);
    VkCommandPoolCreateInfo command_pool_info = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, .queueFamilyIndex = 0};
    VkCommandPool command_pool;
    CHECK(vkCreateCommandPool(device, &command_pool_info, NULL, &command_pool));
    VkCommandBufferAllocateInfo command_info = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = command_pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer command;
    CHECK(vkAllocateCommandBuffers(device, &command_info, &command));
    int failures = 0;
    for (unsigned explicit_preprocess = 0; explicit_preprocess <= 1; explicit_preprocess++) {
      for (unsigned number = 0; number <= MAX_COUNT_CASE; number++) {
#ifdef DGC_EXECUTION_SET
        set_write.pipeline=(number==4 || number==5) ? consumer : alternative;
        UpdateIndirectExecutionSetPipelineEXT(device,execution_set,1,&set_write);
#endif
        memset(stream.data, 0, 256); memset(output.data, 0, 256); sequences.data[0] = 0;
        CHECK(vkResetCommandBuffer(command, 0));
        VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        CHECK(vkBeginCommandBuffer(command, &begin));
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, producer);
        vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &set, 0, NULL);
        struct { uint64_t stream, cbv0, cbv1, count; uint32_t number, pad;
#ifdef DRAW_VERTEX_BUFFER
          uint64_t vb0,vb1;
#endif
#ifdef DRAW_INDEX_BINDING
          uint64_t ib0,ib1;
#endif
          uint64_t fetch_index;
        } producer_constants = {
            buffer_address(device, stream_input.buffer)+stream_input.offset, cbv_address, cbv_address + 32,
            buffer_address(device, count_input.buffer)+count_input.offset, number, number
#ifdef DRAW_VERTEX_BUFFER
            ,vertex_address,vertex_address+256
#endif
#ifdef DRAW_INDEX_BINDING
            ,buffer_address(device,index_input.buffer)+index_input.offset,buffer_address(device,index_input.buffer)+index_input.offset+128
#endif
            ,buffer_address(device,index_input.buffer)+index_input.offset
#ifdef DRAW_INDEX_BINDING
            +512
#endif
        };
        vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT | DGC_GRAPHICS_STAGES, 0, sizeof(producer_constants), &producer_constants);
        vkCmdDispatch(command, 1, 1, 1);
        VkDrawIndexedIndirectCommand ordinary={.indexCount=6,.instanceCount=1};
        vkCmdUpdateBuffer(command,stream_input.buffer,stream_input.offset+256,sizeof(ordinary),&ordinary);
        vkCmdUpdateBuffer(command,stream_input.buffer,stream_input.offset+292,sizeof(ordinary),&ordinary);
        uint32_t ordinary_count=2,predicate=number&1;
        vkCmdUpdateBuffer(command,stream_input.buffer,stream_input.offset+328,4,&ordinary_count);
        vkCmdUpdateBuffer(command,stream_input.buffer,stream_input.offset+332,4,&predicate);
        VkMemoryBarrier2 barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER_2,
            .srcStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, .srcAccessMask = VK_ACCESS_2_SHADER_WRITE_BIT|VK_ACCESS_2_TRANSFER_WRITE_BIT,
            .dstStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
            .dstAccessMask = VK_ACCESS_2_SHADER_READ_BIT | VK_ACCESS_2_COMMAND_PREPROCESS_READ_BIT_EXT | VK_ACCESS_2_INDIRECT_COMMAND_READ_BIT};
        VkDependencyInfo dependency = {.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO, .memoryBarrierCount = 1, .pMemoryBarriers = &barrier};
        vkCmdPipelineBarrier2(command, &dependency);
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_GRAPHICS, consumer);
        uint64_t baseline = cbv_address + 64;
        vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT | DGC_GRAPHICS_STAGES, 0, 8, &baseline);
        VkGeneratedCommandsInfoEXT generated = {.sType = VK_STRUCTURE_TYPE_GENERATED_COMMANDS_INFO_EXT, .pNext=execution_set ? NULL : &pipeline_info, .indirectExecutionSet=execution_set,
            .shaderStages = DGC_GRAPHICS_STAGES, .indirectCommandsLayout = explicit_preprocess ? explicit_layout : indirect_layout,
            .indirectAddress = producer_constants.stream, .indirectAddressSize = 2*STREAM_STRIDE,
            .preprocessAddress = buffer_address(device, preprocess.buffer), .preprocessSize = memory.memoryRequirements.size,
            .maxSequenceCount = 2, .sequenceCountAddress = producer_constants.count, .maxDrawCount = 1};
#ifdef DRAW_VERTEX_BUFFER
        VkDeviceSize vb_offset=vertex_offset+640,vb_size=96,vb_stride=16;
        vkCmdBindVertexBuffers2(command,0,1,&vertex_buffer,&vb_offset,&vb_size,&vb_stride);
#endif
        if (explicit_preprocess) CmdPreprocessGeneratedCommandsEXT(command, &generated, command);
        VkImageMemoryBarrier2 image_barrier={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER_2,.srcStageMask=VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
            .dstStageMask=VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT,.dstAccessMask=VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT,
            .oldLayout=VK_IMAGE_LAYOUT_UNDEFINED,.newLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,.image=image,
            .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,PROBE_LAYERS}};
        VkDependencyInfo image_dependency={.sType=VK_STRUCTURE_TYPE_DEPENDENCY_INFO,.imageMemoryBarrierCount=1,.pImageMemoryBarriers=&image_barrier};
        vkCmdPipelineBarrier2(command,&image_dependency);
        VkRenderingAttachmentInfo attachment={.sType=VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO,.imageView=view,
            .imageLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR,.storeOp=VK_ATTACHMENT_STORE_OP_STORE};
        VkRenderingInfo rendering={.sType=VK_STRUCTURE_TYPE_RENDERING_INFO,.renderArea={{0,0},{32,16}},.layerCount=PROBE_LAYERS,.colorAttachmentCount=1,.pColorAttachments=&attachment};
        vkCmdBeginRendering(command,&rendering);
#ifdef DRAW_INDEXED
        vkCmdBindIndexBuffer(command,index_input.buffer,index_input.offset+
#ifdef DRAW_INDEX_BINDING
        512
#else
        0
#endif
        ,fetch_type);
#endif
        CmdExecuteGeneratedCommandsEXT(command, explicit_preprocess, &generated);
#ifdef SPARSE_VERTEX_BUFFER
        vkCmdDraw(command,6,1,0x10000000u,0);
#endif
#ifdef DRAW_INDEXED
        switch(number%4) {
        case 0: vkCmdDrawIndexed(command,6,1,0,0,0); break;
        case 1: vkCmdDrawIndexedIndirect(command,stream_input.buffer,stream_input.offset+256,1,36); break;
        case 2: vkCmdDrawIndexedIndirectCount(command,stream_input.buffer,stream_input.offset+256,stream_input.buffer,stream_input.offset+328,2,36); break;
        default: {
            VkConditionalRenderingBeginInfoEXT cond={.sType=VK_STRUCTURE_TYPE_CONDITIONAL_RENDERING_BEGIN_INFO_EXT,
                .buffer=stream_input.buffer,.offset=stream_input.offset+332,
                .flags=explicit_preprocess?VK_CONDITIONAL_RENDERING_INVERTED_BIT_EXT:0};
            CmdBeginConditionalRenderingEXT(command,&cond);
            vkCmdDrawIndexedIndirect(command,stream_input.buffer,stream_input.offset+256,1,36);
            CmdEndConditionalRenderingEXT(command);
            break;
        }
        }
#else
        vkCmdDraw(command,6,1,0,0);
#endif
        vkCmdEndRendering(command);
        image_barrier.srcStageMask=VK_PIPELINE_STAGE_2_COLOR_ATTACHMENT_OUTPUT_BIT; image_barrier.srcAccessMask=VK_ACCESS_2_COLOR_ATTACHMENT_WRITE_BIT;
        image_barrier.dstStageMask=VK_PIPELINE_STAGE_2_TRANSFER_BIT; image_barrier.dstAccessMask=VK_ACCESS_2_TRANSFER_READ_BIT;
        image_barrier.oldLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL; image_barrier.newLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        vkCmdPipelineBarrier2(command,&image_dependency);
        VkBufferImageCopy copy={.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,PROBE_LAYERS},.imageExtent={32,16,1}};
        vkCmdCopyImageToBuffer(command,image,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,output.buffer,1,&copy);
        barrier.srcStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT;
        barrier.srcAccessMask = VK_ACCESS_2_SHADER_WRITE_BIT | VK_ACCESS_2_TRANSFER_WRITE_BIT;
        barrier.dstStageMask = VK_PIPELINE_STAGE_2_HOST_BIT;
        barrier.dstAccessMask = VK_ACCESS_2_HOST_READ_BIT;
        vkCmdPipelineBarrier2(command, &dependency);
        CHECK(vkEndCommandBuffer(command));
#ifdef SPARSE_VERTEX_BUFFER
        unsigned physical[2]={number%3,(number+1)%3};
        memset(vertices.data,0,3*65536);
        for (unsigned v=0;v<6;v++) {
            unsigned logical=(unsigned)vertex_offset+640+v*16+8;
            write_position((uint8_t *)vertices.data+physical[logical/65536]*65536+logical%65536,positions[v]);
        }
        VkSparseMemoryBind binds[3];
        for (unsigned page=0;page<3;page++) binds[page]=(VkSparseMemoryBind){
            .resourceOffset=page*65536,.size=65536,.memory=page<2 && !(page==0 && number==3)?vertices.memory:VK_NULL_HANDLE,
            .memoryOffset=page<2?physical[page]*65536:0};
        VkSparseBufferMemoryBindInfo buffer_bind={.buffer=vertex_buffer,.bindCount=3,.pBinds=binds};
        VkBindSparseInfo sparse_bind={.sType=VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,.bufferBindCount=1,.pBufferBinds=&buffer_bind};
#ifdef SPARSE_STAGE_BUFFERS
        VkSparseMemoryBind cbv_binds[3];
        for (unsigned page=0;page<3;page++) cbv_binds[page]=(VkSparseMemoryBind){
            .resourceOffset=page*65536,.size=65536,.memory=page<2?cbv.memory:VK_NULL_HANDLE,
            .memoryOffset=page<2?physical[page]*65536:0};
        memset(cbv.data,0,3*65536);
        for (unsigned byte=0;byte<sizeof(cbv_data);byte++) {
            unsigned logical=65536-16+byte;
            ((uint8_t *)cbv.data)[physical[logical/65536]*65536+logical%65536]=((uint8_t *)cbv_data)[byte];
        }
        VkSparseBufferMemoryBindInfo bindings[2]={buffer_bind,
            {.buffer=cbv_buffer,.bindCount=3,.pBinds=cbv_binds}};
        sparse_bind.bufferBindCount=2;
        sparse_bind.pBufferBinds=bindings;
#endif
        CHECK(vkQueueBindSparse(queue,1,&sparse_bind,VK_NULL_HANDLE));
#endif
        VkSparseMemoryBind fetch_binds[3][3];
        fetch_binding(fetch_binds[0],stream,number); fetch_binding(fetch_binds[1],sequences,number);
        if (number==3) for (unsigned p=0;p<3;p++) fetch_binds[0][p].memory=VK_NULL_HANDLE;
        if (number==1) for (unsigned p=0;p<3;p++) fetch_binds[1][p].memory=VK_NULL_HANDLE;
        VkSparseBufferMemoryBindInfo fetch_buffers[3]={
            {.buffer=stream_input.buffer,.bindCount=3,.pBinds=fetch_binds[0]},
            {.buffer=count_input.buffer,.bindCount=3,.pBinds=fetch_binds[1]}};
        unsigned fetch_count=2;
#ifdef DRAW_INDEXED
        fetch_binding(fetch_binds[2],indices,number);
        if (number==2) for (unsigned p=0;p<3;p++) fetch_binds[2][p].memory=VK_NULL_HANDLE;
        fetch_write(indices,number,index_input.offset,index_data,sizeof(index_data));
        fetch_write(indices,number,index_input.offset+512,index_data,sizeof(index_data));
        fetch_buffers[fetch_count++]=(VkSparseBufferMemoryBindInfo){.buffer=index_input.buffer,.bindCount=3,.pBinds=fetch_binds[2]};
#endif
        VkBindSparseInfo fetch_sparse={.sType=VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,.bufferBindCount=fetch_count,.pBufferBinds=fetch_buffers};
        CHECK(vkQueueBindSparse(queue,1,&fetch_sparse,VK_NULL_HANDLE));
        VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &command};
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        uint32_t left=output.data[8*32+
#ifdef SPARSE_VERTEX_BUFFER
        1
#else
        4
#endif
        ],right=output.data[(PROBE_LAYERS-1)*32*16+8*32+28],center=output.data[8*32+16];
        uint32_t expected_left=number ? 0xff0000ff : 0;
        uint32_t expected_right=number>1 ? 0xff00ff00 : 0;
#if defined(DRAW_VERTEX_BUFFER) || defined(DRAW_INDEX_BINDING)
        if (number==4 || number==5) expected_left=0;
#endif
#ifdef DRAW_INDEX_BINDING
        if (number==7) expected_left=0;
#endif
#ifdef DGC_EXECUTION_SET
        if (number!=4 && number!=5) {
            if ((number & 1)==0 && expected_left) expected_left=0xffff0000;
            if ((number & 1)!=0 && expected_right) expected_right=0xff0000ff;
        }
#endif
#ifdef DGC_EXECUTION_ORDER
        expected_left=expected_right=number>1 ? expected_right : expected_left;
#endif
#ifdef DGC_GEOMETRY_EMPTY
        expected_left=0;
#endif
#ifdef SPARSE_VERTEX_BUFFER
        if (number==3) expected_left=0;
#endif
        uint32_t expected_center=0xffff0000;
        if (number>=1 && number<=3) expected_left=expected_right=0;
#ifdef DRAW_INDEXED
        if (number%4==3 && explicit_preprocess) expected_center=expected_right;
        if (number==2 || number==3) expected_center=0;
#endif
        int passed=left==expected_left && right==expected_right && center==expected_center;
#ifdef DGC_GEOMETRY_LAYERS
        printf("layer cross=%08x/%08x/%08x\n",output.data[8*32+28],output.data[32*16+8*32+4],output.data[32*16+8*32+16]);
        passed=passed && output.data[8*32+28]==0 && output.data[32*16+8*32+4]==0 && output.data[32*16+8*32+16]==expected_right;
#endif
        printf("DGC DRAW explicit=%u gpu-count=%u pixels=%08x/%08x restored=%08x %s\n",
               explicit_preprocess,number,left,right,center,passed?"PASS":"FAIL");
        failures += !passed;
      }
    }
    CHECK(vkDeviceWaitIdle(device));
    vkDestroyCommandPool(device, command_pool, NULL);
    vkDestroyDescriptorPool(device, pool, NULL);
#ifdef DRAW_INDEXED
    vkDestroyBuffer(device,index_input.buffer,NULL);
    free_buffer(device,indices);
#endif
#ifdef DRAW_VERTEX_BUFFER
#ifdef SPARSE_VERTEX_BUFFER
    vkDestroyBuffer(device,vertex_buffer,NULL);
#endif
    free_buffer(device,vertices);
#endif
#ifdef SPARSE_STAGE_BUFFERS
    vkDestroyBuffer(device,cbv_buffer,NULL);
#endif
    vkDestroyBuffer(device,stream_input.buffer,NULL); vkDestroyBuffer(device,count_input.buffer,NULL);
    free_buffer(device, stream); free_buffer(device, cbv); free_buffer(device, sequences);
    free_buffer(device, preprocess); free_buffer(device, output);
    DestroyIndirectCommandsLayoutEXT(device, explicit_layout, NULL);
    DestroyIndirectCommandsLayoutEXT(device, indirect_layout, NULL);
#ifdef DGC_EXECUTION_SET
    DestroyIndirectExecutionSetEXT(device,execution_set,NULL);
    vkDestroyPipeline(device,alternative,NULL);
#endif
    vkDestroyPipeline(device, producer, NULL); vkDestroyPipeline(device, consumer, NULL);
    vkDestroyPipelineLayout(device, layout, NULL); vkDestroyDescriptorSetLayout(device, set_layout, NULL);
    vkDestroyImageView(device,view,NULL); vkDestroyImage(device,image,NULL); vkFreeMemory(device,image_memory,NULL);
    vkDestroyDevice(device, NULL); vkDestroyInstance(instance, NULL);
    return failures ? 1 : 0;
}
