#define main texel_unused_main
#include "kosmickrisp_texel_probe.c"
#undef main
#ifdef INTERLOCK_SAMPLE
#define SAMPLE_COUNT 4
#else
#define SAMPLE_COUNT 1
#endif
#define VALUE_COUNT (512 * SAMPLE_COUNT)

struct image_allocation {
  VkImage image;
  VkImageView view;
  VkDeviceMemory memory;
};

static struct image_allocation make_image(VkPhysicalDevice gpu, VkDevice device,
                                          VkFormat format,
                                          VkImageUsageFlags usage) {
  struct image_allocation result = {0};
  VkImageCreateInfo image = {.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
                             .imageType = VK_IMAGE_TYPE_2D,
                             .format = format,
                             .extent = {32, 16, 1},
                             .mipLevels = 1,
                             .arrayLayers = 1,
                             .samples = VK_SAMPLE_COUNT_1_BIT,
                             .tiling = VK_IMAGE_TILING_OPTIMAL,
                             .usage = usage,
                             .sharingMode = VK_SHARING_MODE_EXCLUSIVE};
  if (format == VK_FORMAT_R32_UINT)
    image.arrayLayers = SAMPLE_COUNT;
  else
    image.samples = SAMPLE_COUNT;
  CHECK(vkCreateImage(device, &image, NULL, &result.image));
  VkMemoryRequirements requirements;
  vkGetImageMemoryRequirements(device, result.image, &requirements);
  VkPhysicalDeviceMemoryProperties properties;
  vkGetPhysicalDeviceMemoryProperties(gpu, &properties);
  uint32_t type = 0;
  while (!(requirements.memoryTypeBits & (1u << type)))
    ++type;
  VkMemoryAllocateInfo allocate = {.sType =
                                       VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                                   .allocationSize = requirements.size,
                                   .memoryTypeIndex = type};
  CHECK(vkAllocateMemory(device, &allocate, NULL, &result.memory));
  CHECK(vkBindImageMemory(device, result.image, result.memory, 0));
  VkImageViewCreateInfo view = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
      .image = result.image,
      .viewType = VK_IMAGE_VIEW_TYPE_2D,
      .format = format,
      .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
  if (format == VK_FORMAT_R32_UINT && SAMPLE_COUNT > 1) {
    view.viewType = VK_IMAGE_VIEW_TYPE_2D_ARRAY;
    view.subresourceRange.layerCount = SAMPLE_COUNT;
  }
  CHECK(vkCreateImageView(device, &view, NULL, &result.view));
  return result;
}

static VkShaderModule module(VkDevice device, const char *directory,
                             const char *name) {
  char path[4096];
  snprintf(path, sizeof(path), "%s/%s.spv", directory, name);
  FILE *file = fopen(path, "rb");
  if (!file)
    exit(1);
  fseek(file, 0, SEEK_END);
  long bytes = ftell(file);
  rewind(file);
  uint32_t *code = malloc(bytes);
  if (fread(code, 1, bytes, file) != (size_t)bytes)
    exit(1);
  fclose(file);
  VkShaderModuleCreateInfo info = {
      .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
      .codeSize = bytes,
      .pCode = code};
  VkShaderModule result;
  CHECK(vkCreateShaderModule(device, &info, NULL, &result));
  free(code);
  return result;
}

static VkPipeline pipeline(VkDevice device, VkPipelineCache cache,
                           VkPipelineLayout layout, const char *directory,
                           const char *fragment) {
  VkShaderModule vs = module(device, directory, "interlock-vertex"),
                 fs = module(device, directory, fragment);
  VkPipelineShaderStageCreateInfo stages[] = {
      {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
       .stage = VK_SHADER_STAGE_VERTEX_BIT,
       .module = vs,
       .pName = "main"},
      {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
       .stage = VK_SHADER_STAGE_FRAGMENT_BIT,
       .module = fs,
       .pName = "main"}};
  VkPipelineVertexInputStateCreateInfo vi = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
  VkPipelineInputAssemblyStateCreateInfo ia = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
      .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
  VkViewport viewport = {0, 0, 32, 16, 0, 1};
  VkRect2D scissor = {{0, 0}, {32, 16}};
  VkPipelineViewportStateCreateInfo vp = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
      .viewportCount = 1,
      .pViewports = &viewport,
      .scissorCount = 1,
      .pScissors = &scissor};
  VkPipelineRasterizationStateCreateInfo rs = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
      .polygonMode = VK_POLYGON_MODE_FILL,
      .cullMode = VK_CULL_MODE_NONE,
      .lineWidth = 1};
  VkPipelineMultisampleStateCreateInfo ms = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
      .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT};
  ms.rasterizationSamples = SAMPLE_COUNT;
  ms.sampleShadingEnable = SAMPLE_COUNT > 1;
  ms.minSampleShading = 1;
  VkPipelineColorBlendAttachmentState attachment = {.colorWriteMask = 15};
  VkPipelineColorBlendStateCreateInfo cb = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
      .attachmentCount = 1,
      .pAttachments = &attachment};
  VkFormat format = VK_FORMAT_R8G8B8A8_UNORM;
  VkPipelineRenderingCreateInfo rendering = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO,
      .colorAttachmentCount = 1,
      .pColorAttachmentFormats = &format};
  VkPipelineCreateFlags2CreateInfoKHR indirect_flags = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_CREATE_FLAGS_2_CREATE_INFO_KHR,
      .flags = VK_PIPELINE_CREATE_2_INDIRECT_BINDABLE_BIT_EXT};
  rendering.pNext = &indirect_flags;
  VkGraphicsPipelineCreateInfo info = {
      .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
      .pNext = &rendering,
      .stageCount = 2,
      .pStages = stages,
      .pVertexInputState = &vi,
      .pInputAssemblyState = &ia,
      .pViewportState = &vp,
      .pRasterizationState = &rs,
      .pMultisampleState = &ms,
      .pColorBlendState = &cb,
      .layout = layout};
  VkPipeline result;
  CHECK(vkCreateGraphicsPipelines(device, cache, 1, &info, NULL, &result));
  vkDestroyShaderModule(device, vs, NULL);
  vkDestroyShaderModule(device, fs, NULL);
  return result;
}

static void image_barrier(VkCommandBuffer command, VkImage image,
                          VkImageLayout old, VkImageLayout next,
                          VkPipelineStageFlags source,
                          VkPipelineStageFlags destination, VkAccessFlags read,
                          VkAccessFlags write) {
  VkImageMemoryBarrier barrier = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
      .srcAccessMask = read,
      .dstAccessMask = write,
      .oldLayout = old,
      .newLayout = next,
      .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
      .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
      .image = image,
      .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
  if (next != VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL)
    barrier.subresourceRange.layerCount = SAMPLE_COUNT;
  vkCmdPipelineBarrier(command, source, destination, 0, 0, NULL, 0, NULL, 1,
                       &barrier);
}

int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  VkApplicationInfo application = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                                   .apiVersion = VK_API_VERSION_1_3};
  VkInstanceCreateInfo create_instance = {
      .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
      .pApplicationInfo = &application};
  VkInstance instance;
  CHECK(vkCreateInstance(&create_instance, NULL, &instance));
  VkPhysicalDevice gpu;
  uint32_t count = 1;
  CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
  VkPhysicalDeviceFragmentShaderInterlockFeaturesEXT interlock = {
      .sType =
          VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_SHADER_INTERLOCK_FEATURES_EXT};
  VkPhysicalDeviceFeatures2 available = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,
      .pNext = &interlock};
  vkGetPhysicalDeviceFeatures2(gpu, &available);
  printf("FEATURE pixel=%u sample=%u shading_rate=%u\n",
         interlock.fragmentShaderPixelInterlock,
         interlock.fragmentShaderSampleInterlock,
         interlock.fragmentShaderShadingRateInterlock);
  if (strcmp(argv[1], "--cache-info") == 0) {
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(gpu, &properties);
    uint32_t extension_count = 0;
    CHECK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &extension_count,
                                               NULL));
    VkExtensionProperties *extensions =
        calloc(extension_count, sizeof(*extensions));
    if (!extensions)
      return 1;
    CHECK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &extension_count,
                                               extensions));
    int interlock_extension = 0, dgc = 0;
    for (uint32_t i = 0; i < extension_count; ++i) {
      interlock_extension |=
          strcmp(extensions[i].extensionName,
                 VK_EXT_FRAGMENT_SHADER_INTERLOCK_EXTENSION_NAME) == 0;
      dgc |= strcmp(extensions[i].extensionName,
                    VK_EXT_DEVICE_GENERATED_COMMANDS_EXTENSION_NAME) == 0;
    }
    free(extensions);
    printf("{\"pipeline_cache_uuid\":\"");
    for (unsigned i = 0; i < VK_UUID_SIZE; ++i)
      printf("%02x", properties.pipelineCacheUUID[i]);
    printf("\",\"interlock\":%s,\"pixel\":%s,\"sample\":%s,\"shading_rate\":%s,"
           "\"dgc\":%s}\n",
           interlock_extension ? "true" : "false",
           interlock.fragmentShaderPixelInterlock ? "true" : "false",
           interlock.fragmentShaderSampleInterlock ? "true" : "false",
           interlock.fragmentShaderShadingRateInterlock ? "true" : "false",
           dgc ? "true" : "false");
    vkDestroyInstance(instance, NULL);
    return 0;
  }
  if (!interlock.fragmentShaderPixelInterlock)
    return 3;
  interlock.fragmentShaderSampleInterlock =
      interlock.fragmentShaderShadingRateInterlock = VK_FALSE;
  if (SAMPLE_COUNT > 1)
    interlock.fragmentShaderSampleInterlock = VK_TRUE;
  float priority = 1;
  uint32_t family = 0;
  uint32_t families = 0;
  vkGetPhysicalDeviceQueueFamilyProperties(gpu, &families, NULL);
  VkQueueFamilyProperties *queues = calloc(families, sizeof(*queues));
  vkGetPhysicalDeviceQueueFamilyProperties(gpu, &families, queues);
  while (family < families &&
         !(queues[family].queueFlags & VK_QUEUE_GRAPHICS_BIT))
    ++family;
  free(queues);
  if (family == families)
    return 4;
  VkDeviceQueueCreateInfo queue_info = {
      .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
      .queueFamilyIndex = family,
      .queueCount = 1,
      .pQueuePriorities = &priority};
  VkPhysicalDeviceVulkan13Features features13 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES,
      .pNext = &interlock,
      .dynamicRendering = VK_TRUE,
      .robustImageAccess = VK_TRUE};
  VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT dgc_feature = {
      .sType =
          VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DEVICE_GENERATED_COMMANDS_FEATURES_EXT,
      .pNext = &interlock,
      .deviceGeneratedCommands = VK_TRUE};
  VkPhysicalDeviceMaintenance5FeaturesKHR maintenance5 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_5_FEATURES_KHR,
      .pNext = &dgc_feature,
      .maintenance5 = VK_TRUE};
  VkPhysicalDeviceVulkan11Features features11 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES,
      .pNext = &maintenance5,
      .shaderDrawParameters = VK_TRUE};
  VkPhysicalDeviceVulkan12Features features12 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
      .pNext = &features11,
      .bufferDeviceAddress = VK_TRUE};
  features13.pNext = &features12;
  VkPhysicalDeviceFeatures features = {.robustBufferAccess = VK_TRUE,
                                       .fragmentStoresAndAtomics = VK_TRUE,
                                       .shaderStorageImageArrayDynamicIndexing =
                                           VK_TRUE};
  features.sampleRateShading = SAMPLE_COUNT > 1;
  const char *extensions[] = {VK_EXT_FRAGMENT_SHADER_INTERLOCK_EXTENSION_NAME,
                              VK_EXT_DEVICE_GENERATED_COMMANDS_EXTENSION_NAME,
                              VK_KHR_MAINTENANCE_5_EXTENSION_NAME};
  VkDeviceCreateInfo create_device = {.sType =
                                          VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                                      .pNext = &features13,
                                      .pEnabledFeatures = &features,
                                      .queueCreateInfoCount = 1,
                                      .pQueueCreateInfos = &queue_info,
                                      .enabledExtensionCount = 3,
                                      .ppEnabledExtensionNames = extensions};
  VkDevice device;
  CHECK(vkCreateDevice(gpu, &create_device, NULL, &device));
  VkQueue queue;
  vkGetDeviceQueue(device, family, 0, &queue);
  struct allocation buffers[2], readback;
  for (unsigned i = 0; i < 2; ++i)
    buffers[i] = make_buffer_size(gpu, device,
                                  VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                                      VK_BUFFER_USAGE_TRANSFER_DST_BIT,
                                  VALUE_COUNT * 4);
  readback = make_buffer_size(gpu, device, VK_BUFFER_USAGE_TRANSFER_DST_BIT,
                              VALUE_COUNT * 4 * 2);
  struct image_allocation images[2];
  for (unsigned i = 0; i < 2; ++i)
    images[i] = make_image(gpu, device, VK_FORMAT_R32_UINT,
                           VK_IMAGE_USAGE_STORAGE_BIT |
                               VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                               VK_IMAGE_USAGE_TRANSFER_DST_BIT);
  struct image_allocation color =
      make_image(gpu, device, VK_FORMAT_R8G8B8A8_UNORM,
                 VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
  VkDescriptorSetLayoutBinding bindings[] = {
      {.binding = 3,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT},
      {.binding = 7,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
       .descriptorCount = 2,
       .stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT}};
  VkDescriptorSetLayoutCreateInfo set_info = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 2,
      .pBindings = bindings};
  VkDescriptorSetLayout set_layout;
  CHECK(vkCreateDescriptorSetLayout(device, &set_info, NULL, &set_layout));
  VkPushConstantRange push = {.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT,
                              .size = 4};
  VkPipelineLayoutCreateInfo layout_info = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &set_layout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &push};
  VkPipelineLayout layout;
  CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
  VkPipelineCacheCreateInfo cache_info = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
  VkPipelineCache cache;
  CHECK(vkCreatePipelineCache(device, &cache_info, NULL, &cache));
  VkPipeline pipelines[] = {
      pipeline(device, cache, layout, argv[1], "interlock-fragment"),
      pipeline(device, cache, layout, argv[1], "interlock-alternate")};
  size_t cache_size = 0;
  CHECK(vkGetPipelineCacheData(device, cache, &cache_size, NULL));
  void *cache_data = malloc(cache_size);
  if (!cache_data)
    return 6;
  CHECK(vkGetPipelineCacheData(device, cache, &cache_size, cache_data));
  vkDestroyPipeline(device, pipelines[0], NULL);
  vkDestroyPipeline(device, pipelines[1], NULL);
  vkDestroyPipelineCache(device, cache, NULL);
  cache_info.initialDataSize = cache_size;
  cache_info.pInitialData = cache_data;
  CHECK(vkCreatePipelineCache(device, &cache_info, NULL, &cache));
  free(cache_data);
  pipelines[0] = pipeline(device, cache, layout, argv[1], "interlock-fragment");
  pipelines[1] =
      pipeline(device, cache, layout, argv[1], "interlock-alternate");
  vkDestroyPipelineCache(device, cache, NULL);
  printf("CACHE round_trip_bytes=%zu\n", cache_size);
  PFN_vkCreateIndirectCommandsLayoutEXT create_dgc =
      (PFN_vkCreateIndirectCommandsLayoutEXT)vkGetDeviceProcAddr(
          device, "vkCreateIndirectCommandsLayoutEXT");
  PFN_vkDestroyIndirectCommandsLayoutEXT destroy_dgc =
      (PFN_vkDestroyIndirectCommandsLayoutEXT)vkGetDeviceProcAddr(
          device, "vkDestroyIndirectCommandsLayoutEXT");
  PFN_vkGetGeneratedCommandsMemoryRequirementsEXT dgc_requirements =
      (PFN_vkGetGeneratedCommandsMemoryRequirementsEXT)vkGetDeviceProcAddr(
          device, "vkGetGeneratedCommandsMemoryRequirementsEXT");
  PFN_vkCmdExecuteGeneratedCommandsEXT execute_dgc =
      (PFN_vkCmdExecuteGeneratedCommandsEXT)vkGetDeviceProcAddr(
          device, "vkCmdExecuteGeneratedCommandsEXT");
  PFN_vkCmdPreprocessGeneratedCommandsEXT preprocess_dgc =
      (PFN_vkCmdPreprocessGeneratedCommandsEXT)vkGetDeviceProcAddr(
          device, "vkCmdPreprocessGeneratedCommandsEXT");
  PFN_vkCreateIndirectExecutionSetEXT create_execution =
      (PFN_vkCreateIndirectExecutionSetEXT)vkGetDeviceProcAddr(
          device, "vkCreateIndirectExecutionSetEXT");
  PFN_vkUpdateIndirectExecutionSetPipelineEXT update_execution =
      (PFN_vkUpdateIndirectExecutionSetPipelineEXT)vkGetDeviceProcAddr(
          device, "vkUpdateIndirectExecutionSetPipelineEXT");
  PFN_vkDestroyIndirectExecutionSetEXT destroy_execution =
      (PFN_vkDestroyIndirectExecutionSetEXT)vkGetDeviceProcAddr(
          device, "vkDestroyIndirectExecutionSetEXT");
  if (!create_dgc || !destroy_dgc || !dgc_requirements || !execute_dgc ||
      !preprocess_dgc || !create_execution || !update_execution ||
      !destroy_execution)
    return 5;
  VkIndirectExecutionSetPipelineInfoEXT execution_pipeline = {
      .sType = VK_STRUCTURE_TYPE_INDIRECT_EXECUTION_SET_PIPELINE_INFO_EXT,
      .initialPipeline = pipelines[0],
      .maxPipelineCount = 2};
  VkIndirectExecutionSetCreateInfoEXT execution_info = {
      .sType = VK_STRUCTURE_TYPE_INDIRECT_EXECUTION_SET_CREATE_INFO_EXT,
      .type = VK_INDIRECT_EXECUTION_SET_INFO_TYPE_PIPELINES_EXT,
      .info.pPipelineInfo = &execution_pipeline};
  VkIndirectExecutionSetEXT execution_set;
  CHECK(create_execution(device, &execution_info, NULL, &execution_set));
  VkWriteIndirectExecutionSetPipelineEXT execution_write = {
      .sType = VK_STRUCTURE_TYPE_WRITE_INDIRECT_EXECUTION_SET_PIPELINE_EXT,
      .index = 1,
      .pipeline = pipelines[1]};
  update_execution(device, execution_set, 1, &execution_write);
  VkIndirectCommandsExecutionSetTokenEXT execution_token = {
      .type = VK_INDIRECT_EXECUTION_SET_INFO_TYPE_PIPELINES_EXT,
      .shaderStages =
          VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT};
  VkIndirectCommandsPushConstantTokenEXT push_token = {
      .updateRange = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 4}};
  VkIndirectCommandsLayoutTokenEXT tokens[] = {
      {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,
       .type = VK_INDIRECT_COMMANDS_TOKEN_TYPE_EXECUTION_SET_EXT,
       .offset = 0,
       .data.pExecutionSet = &execution_token},
      {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,
       .type = VK_INDIRECT_COMMANDS_TOKEN_TYPE_PUSH_CONSTANT_EXT,
       .offset = 4,
       .data.pPushConstant = &push_token},
      {.sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_TOKEN_EXT,
       .type = VK_INDIRECT_COMMANDS_TOKEN_TYPE_DRAW_EXT,
       .offset = 8}};
  VkIndirectCommandsLayoutEXT dgc_layouts[3];
  struct allocation preprocess[3];
  VkGeneratedCommandsPipelineInfoEXT pipeline_info = {
      .sType = VK_STRUCTURE_TYPE_GENERATED_COMMANDS_PIPELINE_INFO_EXT,
      .pipeline = pipelines[0]};
  VkBufferUsageFlags address_usage = VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT |
                                     VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
  for (unsigned i = 0; i < 3; ++i) {
    VkIndirectCommandsLayoutCreateInfoEXT create = {
        .sType = VK_STRUCTURE_TYPE_INDIRECT_COMMANDS_LAYOUT_CREATE_INFO_EXT,
        .flags =
            i == 2
                ? VK_INDIRECT_COMMANDS_LAYOUT_USAGE_EXPLICIT_PREPROCESS_BIT_EXT
                : 0,
        .shaderStages = VK_SHADER_STAGE_ALL_GRAPHICS,
        .indirectStride = 24,
        .pipelineLayout = layout,
        .tokenCount = i ? 3 : 2,
        .pTokens = i ? tokens : &tokens[1]};
    CHECK(create_dgc(device, &create, NULL, &dgc_layouts[i]));
    VkGeneratedCommandsMemoryRequirementsInfoEXT requirements = {
        .sType =
            VK_STRUCTURE_TYPE_GENERATED_COMMANDS_MEMORY_REQUIREMENTS_INFO_EXT,
        .pNext = i ? NULL : &pipeline_info,
        .indirectExecutionSet = i ? execution_set : VK_NULL_HANDLE,
        .indirectCommandsLayout = dgc_layouts[i],
        .maxSequenceCount = 2,
        .maxDrawCount = 1};
    VkMemoryRequirements2 memory = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2};
    dgc_requirements(device, &requirements, &memory);
    preprocess[i] = make_buffer_size(gpu, device, address_usage | 0x80000000u,
                                     memory.memoryRequirements.size);
  }
  struct allocation stream =
      make_buffer_size(gpu, device,
                       address_usage | VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT |
                           VK_BUFFER_USAGE_TRANSFER_DST_BIT,
                       48);
  VkBufferDeviceAddressInfo stream_address = {
      .sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO,
      .buffer = stream.buffer};
  VkDescriptorPoolSize sizes[] = {{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2},
                                  {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 4}};
  VkDescriptorPoolCreateInfo pool_info = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 2,
      .poolSizeCount = 2,
      .pPoolSizes = sizes};
  VkDescriptorPool pool;
  CHECK(vkCreateDescriptorPool(device, &pool_info, NULL, &pool));
  VkDescriptorSetLayout layouts[] = {set_layout, set_layout};
  VkDescriptorSet sets[2];
  VkDescriptorSetAllocateInfo allocate_sets = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
      .descriptorPool = pool,
      .descriptorSetCount = 2,
      .pSetLayouts = layouts};
  CHECK(vkAllocateDescriptorSets(device, &allocate_sets, sets));
  for (unsigned i = 0; i < 2; ++i) {
    VkDescriptorBufferInfo b = {.buffer = buffers[i].buffer,
                                .range = VALUE_COUNT * 4};
    VkDescriptorImageInfo views[] = {
        {.imageView = images[0].view, .imageLayout = VK_IMAGE_LAYOUT_GENERAL},
        {.imageView = images[1].view, .imageLayout = VK_IMAGE_LAYOUT_GENERAL}};
    VkWriteDescriptorSet writes[] = {
        {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
         .dstSet = sets[i],
         .dstBinding = 3,
         .descriptorCount = 1,
         .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
         .pBufferInfo = &b},
        {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
         .dstSet = sets[i],
         .dstBinding = 7,
         .descriptorCount = 2,
         .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
         .pImageInfo = views}};
    vkUpdateDescriptorSets(device, 2, writes, 0, NULL);
  }
  VkCommandPoolCreateInfo command_pool_info = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
      .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT,
      .queueFamilyIndex = family};
  VkCommandPool command_pool;
  CHECK(vkCreateCommandPool(device, &command_pool_info, NULL, &command_pool));
  VkCommandBufferAllocateInfo command_allocate = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
      .commandPool = command_pool,
      .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY,
      .commandBufferCount = 1};
  VkCommandBuffer command;
  CHECK(vkAllocateCommandBuffers(device, &command_allocate, &command));
  for (unsigned mode = 0; mode < 8; ++mode) {
    CHECK(vkResetCommandBuffer(command, 0));
    VkCommandBufferBeginInfo begin = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    CHECK(vkBeginCommandBuffer(command, &begin));
    for (unsigned i = 0; i < 2; ++i) {
      vkCmdFillBuffer(command, buffers[i].buffer, 0, VK_WHOLE_SIZE, 0);
      image_barrier(command, images[i].image, VK_IMAGE_LAYOUT_UNDEFINED,
                    VK_IMAGE_LAYOUT_GENERAL, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                    VK_PIPELINE_STAGE_TRANSFER_BIT, 0,
                    VK_ACCESS_TRANSFER_WRITE_BIT);
      VkClearColorValue zero = {0};
      VkImageSubresourceRange range = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0,
                                       SAMPLE_COUNT};
      vkCmdClearColorImage(command, images[i].image, VK_IMAGE_LAYOUT_GENERAL,
                           &zero, 1, &range);
    }
    if (mode >= 5) {
      uint32_t generated_stream[] = {0, 1, 3,   128, 0,  0, mode >= 6 ? 1 : 0,
                                     0, 3, 128, 0,   128};
      vkCmdUpdateBuffer(command, stream.buffer, 0, sizeof(generated_stream),
                        generated_stream);
      VkMemoryBarrier stream_barrier = {
          .sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
          .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
          .dstAccessMask = VK_ACCESS_COMMAND_PREPROCESS_READ_BIT_EXT |
                           VK_ACCESS_INDIRECT_COMMAND_READ_BIT};
      vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT,
                           VK_PIPELINE_STAGE_COMMAND_PREPROCESS_BIT_EXT |
                               VK_PIPELINE_STAGE_DRAW_INDIRECT_BIT,
                           0, 1, &stream_barrier, 0, NULL, 0, NULL);
    }
    VkMemoryBarrier memory = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                              .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
                              .dstAccessMask = VK_ACCESS_SHADER_READ_BIT |
                                               VK_ACCESS_SHADER_WRITE_BIT};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, 0, 1, &memory,
                         0, NULL, 0, NULL);
    image_barrier(command, color.image, VK_IMAGE_LAYOUT_UNDEFINED,
                  VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                  VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                  VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, 0,
                  VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT);
    VkRenderingAttachmentInfo attachment = {
        .sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO,
        .imageView = color.view,
        .imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
        .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
        .storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE};
    VkRenderingInfo rendering = {.sType = VK_STRUCTURE_TYPE_RENDERING_INFO,
                                 .renderArea = {{0, 0}, {32, 16}},
                                 .layerCount = 1,
                                 .colorAttachmentCount = 1,
                                 .pColorAttachments = &attachment};
    unsigned generated_layout = mode >= 5 ? mode - 5 : 0;
    VkBufferDeviceAddressInfo preprocess_address = {
        .sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO,
        .buffer = preprocess[generated_layout].buffer};
    VkMemoryRequirements preprocess_size;
    vkGetBufferMemoryRequirements(device, preprocess[generated_layout].buffer,
                                  &preprocess_size);
    VkGeneratedCommandsInfoEXT generated = {
        .sType = VK_STRUCTURE_TYPE_GENERATED_COMMANDS_INFO_EXT,
        .pNext = mode == 5 ? &pipeline_info : NULL,
        .shaderStages = VK_SHADER_STAGE_ALL_GRAPHICS,
        .indirectExecutionSet = mode >= 6 ? execution_set : VK_NULL_HANDLE,
        .indirectCommandsLayout = dgc_layouts[generated_layout],
        .indirectAddress = vkGetBufferDeviceAddress(device, &stream_address),
        .indirectAddressSize = 48,
        .preprocessAddress =
            vkGetBufferDeviceAddress(device, &preprocess_address),
        .preprocessSize = preprocess_size.size,
        .maxSequenceCount = 2,
        .maxDrawCount = 1};
    if (mode >= 5) {
      vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_GRAPHICS, pipelines[0]);
      vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_GRAPHICS, layout,
                              0, 1, &sets[0], 0, NULL);
      uint32_t baseline = 0;
      vkCmdPushConstants(command, layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, 4,
                         &baseline);
      if (mode == 7)
        preprocess_dgc(command, &generated, command);
    }
    vkCmdBeginRendering(command, &rendering);
    uint32_t expected_buffer[2] = {0}, expected_image[2] = {0};
    unsigned draws = mode == 0 || mode == 3 ? 1 : 16;
    for (unsigned draw = 0; mode < 5 && draw < draws; ++draw) {
      unsigned b = mode == 2 && draw >= 8 ? 1 : 0;
      unsigned image = mode == 3 || (mode == 2 && draw >= 8) ? 1 : 0;
      unsigned alternate = mode == 4 && draw >= 8 ? 1 : 0;
      vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_GRAPHICS,
                        pipelines[alternate]);
      vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_GRAPHICS, layout,
                              0, 1, &sets[b], 0, NULL);
      vkCmdPushConstants(command, layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, 4,
                         &image);
      unsigned instances = 256 / draws;
      vkCmdDraw(command, 3, instances, 0, draw * instances);
      for (unsigned i = draw * instances; i < (draw + 1) * instances; ++i) {
        expected_buffer[b] = expected_buffer[b] * (alternate ? 17 : 33) + i + 1;
        expected_image[image] =
            expected_image[image] * (alternate ? 17 : 33) + i + 1;
      }
    }
    if (mode >= 5) {
      execute_dgc(command, mode == 7, &generated);
      vkCmdDraw(command, 3, 1, 0, 256);
      for (unsigned i = 0; i <= 256; ++i) {
        unsigned image = i < 128 ? 1 : 0;
        unsigned factor = mode >= 6 && i >= 128 && i < 256 ? 17 : 33;
        expected_buffer[0] = expected_buffer[0] * factor + i + 1;
        expected_image[image] = expected_image[image] * factor + i + 1;
      }
    }
    vkCmdEndRendering(command);
    memory.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
    memory.dstAccessMask =
        VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                         VK_PIPELINE_STAGE_TRANSFER_BIT |
                             VK_PIPELINE_STAGE_HOST_BIT,
                         0, 1, &memory, 0, NULL, 0, NULL);
    for (unsigned i = 0; i < 2; ++i) {
      image_barrier(command, images[i].image, VK_IMAGE_LAYOUT_GENERAL,
                    VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                    VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                    VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_SHADER_WRITE_BIT,
                    VK_ACCESS_TRANSFER_READ_BIT);
      VkBufferImageCopy copy = {
          .bufferOffset = i * VALUE_COUNT * 4,
          .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, SAMPLE_COUNT},
          .imageExtent = {32, 16, 1}};
      vkCmdCopyImageToBuffer(command, images[i].image,
                             VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                             readback.buffer, 1, &copy);
    }
    memory.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    memory.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &memory, 0, NULL, 0,
                         NULL);
    CHECK(vkEndCommandBuffer(command));
    VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                           .commandBufferCount = 1,
                           .pCommandBuffers = &command};
    CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
    CHECK(vkQueueWaitIdle(queue));
    unsigned mismatches = 0;
    for (unsigned i = 0; i < 2; ++i)
      for (unsigned n = 0; n < VALUE_COUNT; ++n) {
        if (buffers[i].data[n] != expected_buffer[i]) {
          if (!mismatches)
            fprintf(stderr,
                    "BUFFER mode=%u binding=%u pixel=%u got=%08x want=%08x\n",
                    mode, i, n, buffers[i].data[n], expected_buffer[i]);
          mismatches++;
        }
        if (readback.data[i * VALUE_COUNT + n] != expected_image[i]) {
          if (!mismatches)
            fprintf(stderr,
                    "IMAGE mode=%u binding=%u pixel=%u got=%08x want=%08x\n",
                    mode, i, n, readback.data[i * VALUE_COUNT + n],
                    expected_image[i]);
          mismatches++;
        }
      }
    printf("INTERLOCK mode=%u buffers=%08x/%08x images=%08x/%08x mismatches=%u "
           "%s\n",
           mode, expected_buffer[0], expected_buffer[1], expected_image[0],
           expected_image[1], mismatches, mismatches ? "FAIL" : "PASS");
    fflush(stdout);
    if (mismatches)
      return 1;
  }
  CHECK(vkDeviceWaitIdle(device));
  vkDestroyCommandPool(device, command_pool, NULL);
  vkDestroyDescriptorPool(device, pool, NULL);
  for (unsigned i = 0; i < 3; ++i) {
    free_buffer(device, preprocess[i]);
    destroy_dgc(device, dgc_layouts[i], NULL);
  }
  free_buffer(device, stream);
  destroy_execution(device, execution_set, NULL);
  for (unsigned i = 0; i < 2; ++i) {
    vkDestroyPipeline(device, pipelines[i], NULL);
    free_buffer(device, buffers[i]);
    vkDestroyImageView(device, images[i].view, NULL);
    vkDestroyImage(device, images[i].image, NULL);
    vkFreeMemory(device, images[i].memory, NULL);
  }
  vkDestroyImageView(device, color.view, NULL);
  vkDestroyImage(device, color.image, NULL);
  vkFreeMemory(device, color.memory, NULL);
  free_buffer(device, readback);
  vkDestroyPipelineLayout(device, layout, NULL);
  vkDestroyDescriptorSetLayout(device, set_layout, NULL);
  vkDestroyDevice(device, NULL);
  vkDestroyInstance(instance, NULL);
  return 0;
}
