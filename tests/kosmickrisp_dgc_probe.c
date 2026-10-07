#ifdef DGC_EXECUTION_SET
#define STREAM_STRIDE 32
#define ACTION_OFFSET 16
#define MAX_COUNT_CASE 7
#else
#define STREAM_STRIDE 24
#define ACTION_OFFSET 8
#define MAX_COUNT_CASE 3
#endif
#define main texel_probe_unused_main
#include "kosmickrisp_texel_probe.c"
#undef main

static uint64_t buffer_address(VkDevice device, VkBuffer buffer) {
    VkBufferDeviceAddressInfo info = {.sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, .buffer = buffer};
    return vkGetBufferDeviceAddress(device, &info);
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
    VkPhysicalDeviceVulkan12Features features12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
        .pNext = &maintenance5, .bufferDeviceAddress = VK_TRUE};
    VkPhysicalDeviceVulkan13Features features13 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES,
        .pNext = &features12, .synchronization2 = VK_TRUE};
    VkPhysicalDeviceFeatures features = {.shaderInt64 = VK_TRUE};
    const char *extensions[] = {VK_EXT_DEVICE_GENERATED_COMMANDS_EXTENSION_NAME, VK_KHR_MAINTENANCE_5_EXTENSION_NAME};
    VkDeviceCreateInfo device_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &features13,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info, .pEnabledFeatures = &features,
        .enabledExtensionCount = 2, .ppEnabledExtensionNames = extensions};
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
    VkDescriptorSetLayoutBinding binding = {.binding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
        .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo set_layout_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 1, .pBindings = &binding};
    VkDescriptorSetLayout set_layout;
    CHECK(vkCreateDescriptorSetLayout(device, &set_layout_info, NULL, &set_layout));
    VkPushConstantRange push = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT, .offset = 0, .size = 40};
    VkPipelineLayoutCreateInfo layout_info = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = &set_layout, .pushConstantRangeCount = 1, .pPushConstantRanges = &push};
    VkPipelineLayout layout;
    CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
    VkPipeline producer = make_pipeline(device, layout, argv[1], "dgc-producer");
    VkPipeline consumer = make_pipeline(device, layout, argv[1], "dgc-consumer");
    VkIndirectExecutionSetEXT execution_set=VK_NULL_HANDLE;
#ifdef DGC_EXECUTION_SET
    VkPipeline alternative = make_pipeline(device,layout,argv[1],"dgc-consumer-alternative");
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
        .type=VK_INDIRECT_EXECUTION_SET_INFO_TYPE_PIPELINES_EXT,.shaderStages=VK_SHADER_STAGE_COMPUTE_BIT};
#endif
    VkIndirectCommandsPushConstantTokenEXT pc_token = {.updateRange = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT, .offset = 0, .size = 8}};
#ifdef SEQUENCE_INDEX
    VkIndirectCommandsPushConstantTokenEXT si_token={.updateRange={.stageFlags=VK_SHADER_STAGE_COMPUTE_BIT,.offset=8,.size=4}};
#endif
    VkIndirectCommandsLayoutTokenEXT tokens[] = {
#ifdef DGC_EXECUTION_SET
        {.sType=VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,
         .type=VK_INDIRECT_COMMANDS_TOKEN_TYPE_EXECUTION_SET_EXT,
         .offset=0,.data.pExecutionSet=&execution_token},
#endif
        {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT, .type = VK_INDIRECT_COMMANDS_TOKEN_TYPE_PUSH_CONSTANT_EXT,
         .offset = ACTION_OFFSET-8, .data.pPushConstant = &pc_token},
#ifdef SEQUENCE_INDEX
        {.sType=VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,.type=VK_INDIRECT_COMMANDS_TOKEN_TYPE_SEQUENCE_INDEX_EXT,.offset=ACTION_OFFSET-8,.data.pPushConstant=&si_token},
#endif
        {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT, .type = VK_INDIRECT_COMMANDS_TOKEN_TYPE_DISPATCH_EXT, .offset = ACTION_OFFSET}};
    VkIndirectCommandsLayoutCreateInfoEXT indirect_layout_info = {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_CREATE_INFO_EXT,
        .shaderStages = VK_SHADER_STAGE_COMPUTE_BIT, .indirectStride = STREAM_STRIDE, .pipelineLayout = layout,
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
    struct allocation stream = make_buffer(gpu, device, address_usage | VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT);
    struct allocation cbv = make_buffer(gpu, device, address_usage);
    struct allocation sequences = make_buffer(gpu, device, address_usage | VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT);
    struct allocation preprocess = make_buffer_size(gpu, device, address_usage | 0x80000000u, memory.memoryRequirements.size);
    struct allocation output = make_buffer(gpu, device, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    uint64_t cbv_address = buffer_address(device, cbv.buffer);
    cbv.data[0] = 0; cbv.data[1] = 0xff0000ff;
    cbv.data[2] = 1; cbv.data[3] = 0xff00ff00;
    cbv.data[4] = 2; cbv.data[5] = 0xffff0000;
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
#ifdef SEPARATE_STATE
    VkCommandBuffer state_command;
    CHECK(vkAllocateCommandBuffers(device,&command_info,&state_command));
#endif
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
        struct { uint64_t stream, cbv0, cbv1, count; uint32_t number, pad; } producer_constants = {
            buffer_address(device, stream.buffer), cbv_address, cbv_address + 8,
            buffer_address(device, sequences.buffer), number, number};
        vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(producer_constants), &producer_constants);
#ifdef DISPATCH_BASE
        vkCmdDispatchBase(command,7,3,2,1,1,1);
#else
        vkCmdDispatch(command, 1, 1, 1);
#endif
        VkMemoryBarrier2 barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER_2,
            .srcStageMask = VK_PIPELINE_STAGE_2_COMPUTE_SHADER_BIT, .srcAccessMask = VK_ACCESS_2_SHADER_WRITE_BIT,
            .dstStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
            .dstAccessMask = VK_ACCESS_2_SHADER_READ_BIT | VK_ACCESS_2_COMMAND_PREPROCESS_READ_BIT_EXT | VK_ACCESS_2_INDIRECT_COMMAND_READ_BIT};
        VkDependencyInfo dependency = {.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO, .memoryBarrierCount = 1, .pMemoryBarriers = &barrier};
        vkCmdPipelineBarrier2(command, &dependency);
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, consumer);
        uint64_t baseline = cbv_address + 16;
        vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, 8, &baseline);
#ifdef SEQUENCE_INDEX
        uint32_t baseline_sequence=2;
        vkCmdPushConstants(command,layout,VK_SHADER_STAGE_COMPUTE_BIT,8,4,&baseline_sequence);
#endif
        VkGeneratedCommandsInfoEXT generated = {.sType = VK_STRUCTURE_TYPE_GENERATED_COMMANDS_INFO_EXT, .pNext=execution_set ? NULL : &pipeline_info, .indirectExecutionSet=execution_set,
            .shaderStages = VK_SHADER_STAGE_COMPUTE_BIT, .indirectCommandsLayout = explicit_preprocess ? explicit_layout : indirect_layout,
            .indirectAddress = producer_constants.stream, .indirectAddressSize = 2*STREAM_STRIDE,
            .preprocessAddress = buffer_address(device, preprocess.buffer), .preprocessSize = memory.memoryRequirements.size,
            .maxSequenceCount = 2, .sequenceCountAddress = producer_constants.count, .maxDrawCount = 1};
        if (explicit_preprocess) {
#ifdef SEPARATE_STATE
            CHECK(vkBeginCommandBuffer(state_command,&begin));
            vkCmdBindPipeline(state_command,VK_PIPELINE_BIND_POINT_COMPUTE,consumer);
            vkCmdBindDescriptorSets(state_command,VK_PIPELINE_BIND_POINT_COMPUTE,layout,0,1,&set,0,NULL);
            vkCmdPushConstants(state_command,layout,VK_SHADER_STAGE_COMPUTE_BIT,0,8,&baseline);
#ifdef SEQUENCE_INDEX
            vkCmdPushConstants(state_command,layout,VK_SHADER_STAGE_COMPUTE_BIT,8,4,&baseline_sequence);
#endif
            CmdPreprocessGeneratedCommandsEXT(command,&generated,state_command);
            CHECK(vkResetCommandBuffer(state_command,0));
#else
            CmdPreprocessGeneratedCommandsEXT(command, &generated, command);
#endif
        }
        CmdExecuteGeneratedCommandsEXT(command, explicit_preprocess, &generated);
        vkCmdDispatch(command, 1, 1, 1);
        barrier.srcStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT;
        barrier.srcAccessMask = VK_ACCESS_2_SHADER_WRITE_BIT;
        barrier.dstStageMask = VK_PIPELINE_STAGE_2_HOST_BIT;
        barrier.dstAccessMask = VK_ACCESS_2_HOST_READ_BIT;
        vkCmdPipelineBarrier2(command, &dependency);
        CHECK(vkEndCommandBuffer(command));
        VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &command};
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        uint32_t expected_left=number ? 0xff0000ff : 0;
        uint32_t expected_right=number>1 ? 0xff00ff00 : 0;
#ifdef DGC_EXECUTION_SET
        if (number!=4 && number!=5) {
            if ((number & 1)==0 && expected_left) expected_left ^= 0x0000ffff;
            if ((number & 1)!=0 && expected_right) expected_right ^= 0x0000ffff;
        }
#endif
        int passed=output.data[0]==expected_left && output.data[1]==expected_right && output.data[2]==0xffff0000;
        printf("DGC explicit=%u gpu-count=%u values=%08x/%08x restored=%08x %s\n",
               explicit_preprocess, number, output.data[0], output.data[1], output.data[2], passed ? "PASS" : "FAIL");
        failures += !passed;
      }
    }
    CHECK(vkDeviceWaitIdle(device));
    vkDestroyCommandPool(device, command_pool, NULL);
    vkDestroyDescriptorPool(device, pool, NULL);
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
    vkDestroyDevice(device, NULL); vkDestroyInstance(instance, NULL);
    return failures ? 1 : 0;
}
