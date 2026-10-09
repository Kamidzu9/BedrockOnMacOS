#define main unused_texel_main
#include "kosmickrisp_texel_probe.c"
#undef main

#define CW 257u
#define CH 129u
#define CL 9u
#define CP 65536u
struct color_format {
  VkFormat format;
  unsigned kind, alpha;
  const char *name;
};
static const struct color_format formats[] = {
    {VK_FORMAT_R32_UINT, 0, 1, "r32ui"},
    {VK_FORMAT_R32_SINT, 1, 1, "r32i"},
    {VK_FORMAT_R32_SFLOAT, 2, 1, "r32f"},
    {VK_FORMAT_R16G16_UINT, 0, 1, "rg16ui"},
    {VK_FORMAT_R16G16_SINT, 1, 1, "rg16i"},
    {VK_FORMAT_R16G16_UNORM, 2, 1, "rg16unorm"},
    {VK_FORMAT_R16G16_SNORM, 2, 1, "rg16snorm"},
    {VK_FORMAT_R16G16_SFLOAT, 2, 1, "rg16f"},
    {VK_FORMAT_R8G8B8A8_UINT, 0, 0, "rgba8ui"},
    {VK_FORMAT_R8G8B8A8_SINT, 1, 0, "rgba8i"},
    {VK_FORMAT_R8G8B8A8_UNORM, 2, 0, "rgba8unorm"},
    {VK_FORMAT_R8G8B8A8_SNORM, 2, 0, "rgba8snorm"},
    {VK_FORMAT_R8G8B8A8_SRGB, 2, 0, "rgba8srgb"},
    {VK_FORMAT_B8G8R8A8_UNORM, 2, 0, "bgra8unorm"},
    {VK_FORMAT_B8G8R8A8_SRGB, 2, 0, "bgra8srgb"},
    {VK_FORMAT_A2B10G10R10_UNORM_PACK32, 2, 0, "rgb10a2unorm"},
    {VK_FORMAT_A2B10G10R10_UINT_PACK32, 0, 0, "rgb10a2ui"},
    {VK_FORMAT_A2R10G10B10_UNORM_PACK32, 2, 0, "bgr10a2unorm"},
    {VK_FORMAT_B10G11R11_UFLOAT_PACK32, 2, 1, "r11g11b10f"},
    {VK_FORMAT_E5B9G9R9_UFLOAT_PACK32, 2, 1, "rgb9e5f"},
    {VK_FORMAT_R8_UNORM, 2, 3, "r8unorm"},
    {VK_FORMAT_R8_SNORM, 2, 3, "r8snorm"},
    {VK_FORMAT_R16_UNORM, 2, 3, "r16unorm"},
    {VK_FORMAT_R16_SNORM, 2, 3, "r16snorm"},
    {VK_FORMAT_R16_SFLOAT, 2, 3, "r16f"}};
static unsigned native_precision(VkFormat format) {
  switch (format) {
  case VK_FORMAT_R8_UNORM:
  case VK_FORMAT_R8G8B8A8_SRGB:
  case VK_FORMAT_B8G8R8A8_SRGB:
  case VK_FORMAT_R8G8B8A8_UNORM:
  case VK_FORMAT_B8G8R8A8_UNORM:
    return 1;
  case VK_FORMAT_R8_SNORM:
  case VK_FORMAT_R8G8B8A8_SNORM:
    return 2;
  case VK_FORMAT_R16_UNORM:
  case VK_FORMAT_R16G16_UNORM:
    return 3;
  case VK_FORMAT_R16_SNORM:
  case VK_FORMAT_R16G16_SNORM:
    return 4;
  case VK_FORMAT_R16_SFLOAT:
  case VK_FORMAT_R16G16_SFLOAT:
    return 5;
  case VK_FORMAT_A2B10G10R10_UNORM_PACK32:
  case VK_FORMAT_A2R10G10B10_UNORM_PACK32:
    return 6;
  case VK_FORMAT_B10G11R11_UFLOAT_PACK32:
    return 7;
  case VK_FORMAT_E5B9G9R9_UFLOAT_PACK32:
    return 8;
  default:
    return 0;
  }
}
static unsigned minimum(unsigned x, unsigned y) { return x < y ? x : y; }
static unsigned mip(unsigned size, unsigned level) {
  return size >> level ? size >> level : 1;
}
static void color_barrier(VkCommandBuffer cmd) {
  VkMemoryBarrier m = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                       .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT,
                       .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT |
                                        VK_ACCESS_MEMORY_WRITE_BIT};
  vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                       VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 1, &m, 0, NULL, 0,
                       NULL);
}
static VkImage color_image(VkPhysicalDevice gpu, VkDevice device,
                           VkFormat format, int sparse,
                           VkDeviceMemory *allocation) {
  VkImageCreateInfo info = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
      .flags = sparse ? (VK_IMAGE_CREATE_SPARSE_BINDING_BIT |
                         VK_IMAGE_CREATE_SPARSE_RESIDENCY_BIT |
                         VK_IMAGE_CREATE_SPARSE_ALIASED_BIT)
                      : 0,
      .imageType = VK_IMAGE_TYPE_2D,
      .format = format,
      .extent = {CW, CH, 1},
      .mipLevels = CL,
      .arrayLayers = 2,
      .samples = VK_SAMPLE_COUNT_1_BIT,
      .tiling = VK_IMAGE_TILING_OPTIMAL,
      .usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
               VK_IMAGE_USAGE_TRANSFER_DST_BIT};
  VkImage image;
  VkFormatProperties formatProperties;
  vkGetPhysicalDeviceFormatProperties(gpu, format, &formatProperties);
  if (formatProperties.optimalTilingFeatures &
      VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT)
    info.usage |= VK_IMAGE_USAGE_STORAGE_BIT;
  CHECK(vkCreateImage(device, &info, NULL, &image));
  if (!sparse) {
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(device, image, &req);
    VkPhysicalDeviceMemoryProperties props;
    vkGetPhysicalDeviceMemoryProperties(gpu, &props);
    unsigned type = 0;
    while (!(req.memoryTypeBits & (1u << type)))
      ++type;
    VkMemoryAllocateInfo a = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                              .allocationSize = req.size,
                              .memoryTypeIndex = type};
    CHECK(vkAllocateMemory(device, &a, NULL, allocation));
    CHECK(vkBindImageMemory(device, image, *allocation, 0));
  }
  return image;
}
static VkImageView color_view(VkDevice device, VkImage image, VkFormat format,
                              unsigned levels) {
  VkImageViewCreateInfo i = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
      .image = image,
      .viewType = VK_IMAGE_VIEW_TYPE_2D_ARRAY,
      .format = format,
      .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, levels, 0, 2}};
  VkImageView view;
  CHECK(vkCreateImageView(device, &i, NULL, &view));
  return view;
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  setvbuf(stdout, NULL, _IONBF, 0);
  unsigned denseOnly = getenv("KK_REDUCTION_DENSE") != NULL;
  VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                           .apiVersion = VK_API_VERSION_1_3};
  VkInstanceCreateInfo ii = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
                             .pApplicationInfo = &app};
  VkInstance instance;
  CHECK(vkCreateInstance(&ii, NULL, &instance));
  unsigned count = 1;
  VkPhysicalDevice gpu;
  CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
  VkPhysicalDeviceProperties properties;
  vkGetPhysicalDeviceProperties(gpu, &properties);
  VkPhysicalDeviceFeatures features;
  vkGetPhysicalDeviceFeatures(gpu, &features);
  if (features.sparseBinding || features.sparseResidencyImage2D ||
      features.shaderResourceResidency)
    return 1;
  float priority = 1;
  VkPhysicalDeviceFeatures enabled = {.shaderStorageImageWriteWithoutFormat =
                                          VK_TRUE};
  VkDeviceQueueCreateInfo q = {.sType =
                                   VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
                               .queueCount = 1,
                               .pQueuePriorities = &priority};
  VkDeviceCreateInfo di = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                           .pEnabledFeatures = &enabled,
                           .queueCreateInfoCount = 1,
                           .pQueueCreateInfos = &q};
  VkDevice device;
  CHECK(vkCreateDevice(gpu, &di, NULL, &device));
  VkQueue queue;
  vkGetDeviceQueue(device, 0, 0, &queue);
  VkCommandPoolCreateInfo ci = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
      .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
  VkCommandPool commands;
  CHECK(vkCreateCommandPool(device, &ci, NULL, &commands));
  VkCommandBufferAllocateInfo ca = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
      .commandPool = commands,
      .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY,
      .commandBufferCount = 1};
  VkCommandBuffer cmd;
  CHECK(vkAllocateCommandBuffers(device, &ca, &cmd));
  VkDescriptorSetLayoutBinding bindings[5] = {
      {.binding = 0,
       .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 1,
       .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 2,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 3,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 4,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT}};
  VkDescriptorSetLayoutCreateInfo li = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 5,
      .pBindings = bindings};
  VkDescriptorSetLayout setLayout;
  CHECK(vkCreateDescriptorSetLayout(device, &li, NULL, &setLayout));
  VkPushConstantRange push = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT,
                              .size = 32};
  VkPipelineLayoutCreateInfo pl = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &setLayout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &push};
  VkPipelineLayout layout;
  CHECK(vkCreatePipelineLayout(device, &pl, NULL, &layout));
  VkPipeline pipelines[3];

  const char *names[] = {"reduction", "reduction", "reduction"};
  pipelines[2] = make_pipeline(device, layout, argv[1], names[2]);
  VkDescriptorPoolSize sizes[] = {
      {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 2},
      {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1},
      {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 2}};
  VkDescriptorPoolCreateInfo dpi = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 1,
      .poolSizeCount = 3,
      .pPoolSizes = sizes};
  VkDescriptorPool pool;
  CHECK(vkCreateDescriptorPool(device, &dpi, NULL, &pool));
  VkDescriptorSetAllocateInfo dai = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
      .descriptorPool = pool,
      .descriptorSetCount = 1,
      .pSetLayouts = &setLayout};
  VkDescriptorSet set;
  CHECK(vkAllocateDescriptorSets(device, &dai, &set));
  VkSamplerCreateInfo si = {
      .sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO,
      .magFilter = VK_FILTER_NEAREST,
      .minFilter = VK_FILTER_NEAREST,
      .mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST,
      .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
      .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
      .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
      .maxLod = CL};
  VkSampler sampler;
  CHECK(vkCreateSampler(device, &si, NULL, &sampler));
  unsigned texels = 0;
  for (unsigned l = 0; l < CL; l++)
    texels += mip(CW, l) * mip(CH, l) * 2;
  struct allocation physical =
      make_buffer_size(gpu, device, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, 14 * CP);
  for (unsigned p = 0; p < 14; p++)
    for (unsigned w = 0; w < CP / 4; w++)
      physical.data[p * CP / 4 + w] =
          0x38003800u | ((p * 31 + w) % 0x700u) | ((w & 1) ? 0x80000000u : 0);
  struct allocation upload = make_buffer_size(
      gpu, device, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, texels * 4);
  struct allocation output = make_buffer_size(
      gpu, device, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, texels * 16 + 48);
  unsigned offset = 0, tail = 0;
  for (unsigned l = 0; l < CL; l++) {
    unsigned w = mip(CW, l), h = mip(CH, l);
    for (unsigned layer = 0; layer < 2; layer++)
      for (unsigned y = 0; y < h; y++)
        for (unsigned x = 0; x < w; x++) {
          unsigned byte =
              layer * 7 * CP + (l ? 6 * CP + tail + (y * w + x) * 4
                                  : ((y / 128) * 3 + x / 128) * CP +
                                        ((y % 128) * 128 + x % 128) * 4);
          unsigned page = byte / CP, word = (byte % CP) / 4;
          upload.data[offset++] =
              page == 1 ? 0
                        : physical.data[(page == 4 ? 0 : page) * CP / 4 + word];
        }
    if (l)
      tail += w * h * 4;
  }
  for (unsigned f = 0; f < sizeof(formats) / sizeof(formats[0]); f++) {
    const struct color_format *fmt = &formats[f];
    if (fmt->kind != 2 || (!denseOnly && f >= 20))
      continue;
    VkDeviceMemory denseMemory = VK_NULL_HANDLE, actualMemory = VK_NULL_HANDLE;
    VkImage sparse = color_image(gpu, device, fmt->format, !denseOnly,
                                 &actualMemory),
            dense = color_image(gpu, device, fmt->format, 0, &denseMemory);
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(device, sparse, &req);
    unsigned n = 1;
    VkSparseImageMemoryRequirements sr;
    vkGetImageSparseMemoryRequirements(device, sparse, &n, &sr);
    if (!denseOnly &&
        (req.size != 14 * CP || req.alignment != CP || n != 1 ||
         sr.imageMipTailFirstLod != 1 || sr.imageMipTailOffset != 6 * CP ||
         sr.imageMipTailStride != 7 * CP || sr.imageMipTailSize != CP))
      return 1;
    VkSparseImageMemoryBind tile[12];
    unsigned nt = 0;
    for (unsigned layer = 0; layer < 2; layer++)
      for (unsigned y = 0; y < 2; y++)
        for (unsigned x = 0; x < 3; x++) {
          unsigned page = layer * 7 + y * 3 + x;
          tile[nt++] = (VkSparseImageMemoryBind){
              .subresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, layer},
              .offset = {(int)x * 128, (int)y * 128, 0},
              .extent = {minimum(128, CW - x * 128), minimum(128, CH - y * 128),
                         1},
              .memory = page == 1 ? VK_NULL_HANDLE : physical.memory,
              .memoryOffset = (page == 4 ? 0 : page) * CP};
        }
    VkSparseMemoryBind tails[2];
    for (unsigned layer = 0; layer < 2; layer++)
      tails[layer] =
          (VkSparseMemoryBind){.resourceOffset = (layer * 7 + 6) * CP,
                               .size = CP,
                               .memory = physical.memory,
                               .memoryOffset = (layer * 7 + 6) * CP};
    VkSparseImageMemoryBindInfo ti = {sparse, nt, tile};
    VkSparseImageOpaqueMemoryBindInfo oi = {sparse, 2, tails};
    VkBindSparseInfo bi = {.sType = VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,
                           .imageBindCount = 1,
                           .pImageBinds = &ti,
                           .imageOpaqueBindCount = 1,
                           .pImageOpaqueBinds = &oi};
    if (!denseOnly)
      CHECK(vkQueueBindSparse(queue, 1, &bi, VK_NULL_HANDLE));
    CHECK(vkQueueWaitIdle(queue));
    VkFormatProperties fp;
    vkGetPhysicalDeviceFormatProperties(gpu, fmt->format, &fp);
    unsigned can_store =
        (fp.optimalTilingFeatures & VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT) != 0;
    printf("FILTER_CAPS %s store=%u\n", fmt->name, can_store);
    VkImageView sparseView = color_view(device, sparse, fmt->format, CL),
                denseView = color_view(device, dense, fmt->format, CL);
    VkImageView sparseStore =
        can_store ? color_view(device, sparse, fmt->format, 1) : VK_NULL_HANDLE;
    VkImageView denseStore =
        can_store ? color_view(device, dense, fmt->format, 1) : VK_NULL_HANDLE;
    VkDescriptorImageInfo desc[4] = {
        {sampler, sparseView, VK_IMAGE_LAYOUT_GENERAL},
        {sampler, denseView, VK_IMAGE_LAYOUT_GENERAL},
        {VK_NULL_HANDLE, sparseStore, VK_IMAGE_LAYOUT_GENERAL},
        {VK_NULL_HANDLE, denseStore, VK_IMAGE_LAYOUT_GENERAL}};
    VkDescriptorBufferInfo out = {output.buffer, 0, VK_WHOLE_SIZE};
    VkWriteDescriptorSet writes[5];
    for (unsigned b = 0; b < (can_store ? 5u : 3u); b++)
      writes[b] = (VkWriteDescriptorSet){
          .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
          .dstSet = set,
          .dstBinding = b,
          .descriptorCount = 1,
          .descriptorType = b == 2  ? VK_DESCRIPTOR_TYPE_STORAGE_BUFFER
                            : b > 2 ? VK_DESCRIPTOR_TYPE_STORAGE_IMAGE
                                    : VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
          .pImageInfo = b == 2 ? NULL : &desc[b > 2 ? b - 1 : b],
          .pBufferInfo = b == 2 ? &out : NULL};
    vkUpdateDescriptorSets(device, can_store ? 5 : 3, writes, 0, NULL);
    for (unsigned phase = 0; phase < 17; phase++) {
      vkDestroySampler(device, sampler, NULL);
      VkSamplerReductionModeCreateInfo reduction = {
          .sType = VK_STRUCTURE_TYPE_SAMPLER_REDUCTION_MODE_CREATE_INFO,
          .reductionMode = (phase == 4 || phase == 6)
                               ? VK_SAMPLER_REDUCTION_MODE_MIN
                           : (phase == 5 || phase == 7)
                               ? VK_SAMPLER_REDUCTION_MODE_MAX
                               : VK_SAMPLER_REDUCTION_MODE_WEIGHTED_AVERAGE};
      si.pNext = &reduction;
      si.minFilter = (phase == 0 || phase == 2 || phase == 13)
                         ? VK_FILTER_NEAREST
                         : VK_FILTER_LINEAR;
      si.magFilter = (phase == 0 || phase == 2 || phase == 12)
                         ? VK_FILTER_NEAREST
                         : VK_FILTER_LINEAR;
      si.mipmapMode = (phase < 2 || phase == 12 || phase == 13)
                          ? VK_SAMPLER_MIPMAP_MODE_NEAREST
                          : VK_SAMPLER_MIPMAP_MODE_LINEAR;
      si.addressModeU = si.addressModeV =
          (phase == 6 || phase == 8) ? VK_SAMPLER_ADDRESS_MODE_REPEAT
          : phase == 9               ? VK_SAMPLER_ADDRESS_MODE_MIRRORED_REPEAT
          : (phase == 7 || phase == 10)
              ? VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_BORDER
          : phase == 11 ? VK_SAMPLER_ADDRESS_MODE_MIRROR_CLAMP_TO_EDGE
                        : VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
      si.borderColor = VK_BORDER_COLOR_FLOAT_OPAQUE_WHITE;
      si.mipLodBias = phase == 14 ? 0.25f : 0;
      si.minLod = phase == 14 ? 1.25f : 0;
      si.maxLod = phase == 14 ? 6.5f : CL;
      CHECK(vkCreateSampler(device, &si, NULL, &sampler));
      VkImageViewMinLodCreateInfoEXT minLod = {
          .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_MIN_LOD_CREATE_INFO_EXT,
          .minLod = phase == 15 ? 1.25f : 0};
      VkImageViewCreateInfo viewInfo = {
          .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
          .pNext = &minLod,
          .viewType = VK_IMAGE_VIEW_TYPE_2D_ARRAY,
          .format = fmt->format,
          .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, CL, 0, 2}};
      vkDestroyImageView(device, sparseView, NULL);
      vkDestroyImageView(device, denseView, NULL);
      viewInfo.image = sparse;
      CHECK(vkCreateImageView(device, &viewInfo, NULL, &sparseView));
      viewInfo.image = dense;
      CHECK(vkCreateImageView(device, &viewInfo, NULL, &denseView));
      desc[0] =
          (VkDescriptorImageInfo){sampler, sparseView, VK_IMAGE_LAYOUT_GENERAL};
      desc[1] =
          (VkDescriptorImageInfo){sampler, denseView, VK_IMAGE_LAYOUT_GENERAL};
      vkUpdateDescriptorSets(device, 3, writes, 0, NULL);
      memset(output.data, 0, texels * 16 + 48);
      CHECK(vkResetCommandBuffer(cmd, 0));
      VkCommandBufferBeginInfo begin = {
          .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
      CHECK(vkBeginCommandBuffer(cmd, &begin));
      if (!phase) {
        VkImageMemoryBarrier transition[2];
        for (unsigned i = 0; i < 2; i++)
          transition[i] = (VkImageMemoryBarrier){
              .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
              .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
              .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED,
              .newLayout = VK_IMAGE_LAYOUT_GENERAL,
              .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
              .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
              .image = i ? dense : sparse,
              .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, CL, 0, 2}};
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                             VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0,
                             NULL, 2, transition);
        unsigned byteOffset = 0;
        for (unsigned l = 0; l < CL; l++)
          for (unsigned layer = 0; layer < 2; layer++) {
            unsigned w = mip(CW, l), h = mip(CH, l);
            VkBufferImageCopy copy = {
                .bufferOffset = byteOffset,
                .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, l, layer, 1},
                .imageExtent = {w, h, 1}};
            vkCmdCopyBufferToImage(cmd, upload.buffer, dense,
                                   VK_IMAGE_LAYOUT_GENERAL, 1, &copy);
            if (denseOnly)
              vkCmdCopyBufferToImage(cmd, upload.buffer, sparse,
                                     VK_IMAGE_LAYOUT_GENERAL, 1, &copy);
            byteOffset += w * h * 4;
          }
      }
      color_barrier(cmd);
      vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE,
                        pipelines[fmt->kind]);
      vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1,
                              &set, 0, NULL);
      unsigned outOffset = 0;
      for (unsigned l = 0; l < 12; l++)
        for (unsigned layer = 0; layer < 2; layer++) {
          unsigned params[8] = {properties.limits.subTexelPrecisionBits |
                                    (native_precision(fmt->format) << 8),
                                properties.limits.mipmapPrecisionBits,
                                l,
                                layer,
                                outOffset,
                                phase,
                                (fmt->format == VK_FORMAT_R32_SFLOAT ? 3
                                 : (fmt->format == VK_FORMAT_R16G16_UNORM ||
                                    fmt->format == VK_FORMAT_R16G16_SNORM ||
                                    fmt->format == VK_FORMAT_R16G16_SFLOAT)
                                     ? 2
                                     : fmt->alpha),
                                ((fmt->format == VK_FORMAT_R8G8B8A8_SRGB ||
                                  fmt->format == VK_FORMAT_B8G8R8A8_SRGB)
                                     ? 1
                                     : 0) |
                                    (denseOnly ? 2 : 0)};
          vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                             sizeof(params), params);
          vkCmdDispatch(cmd, 16, 1, 1);
          outOffset += 1024;
        }
      color_barrier(cmd);
      CHECK(vkEndCommandBuffer(cmd));
      VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                             .commandBufferCount = 1,
                             .pCommandBuffers = &cmd};
      CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
      CHECK(vkQueueWaitIdle(queue));
      unsigned bad = 0;
      for (unsigned i = 0; i < 24 * 1024 * 4; i++)
        if (output.data[i + 12] != 1) {
          if (!bad)
            fprintf(stderr, "FIRST %s phase=%u value=%u actual=%u\n", fmt->name,
                    phase, i, output.data[i + 12]);
          ++bad;
        }
      printf("FILTER %s phase=%u checked=%u mismatches=%u %s\n", fmt->name,
             phase, 24 * 1024 * 4, bad, bad ? "FAIL" : "PASS");
      if (bad) {
        for (unsigned c = 0; c < 4; c++) {
          float a, b, d;
          memcpy(&a, &output.data[c], 4);
          memcpy(&b, &output.data[c + 4], 4);
          memcpy(&d, &output.data[c + 8], 4);
          fprintf(stderr,
                  "DEBUG c=%u fetched=%.9g expected=%.9g sampled=%.9g "
                  "bits=%08x/%08x/%08x\n",
                  c, a, b, d, output.data[c], output.data[c + 4],
                  output.data[c + 8]);
        }
        return 1;
      }
    }
    for (unsigned p = 0; p < 14; p++)
      for (unsigned w = 0; w < CP / 4; w++)
        physical.data[p * CP / 4 + w] =
            0x38003800u | ((p * 31 + w) % 0x700u) | ((w & 1) ? 0x80000000u : 0);
    vkDestroyImageView(device, sparseView, NULL);
    vkDestroyImageView(device, denseView, NULL);
    vkDestroyImageView(device, sparseStore, NULL);
    vkDestroyImageView(device, denseStore, NULL);
    vkDestroyImage(device, sparse, NULL);
    vkDestroyImage(device, dense, NULL);
    vkFreeMemory(device, denseMemory, NULL);
    if (denseOnly)
      vkFreeMemory(device, actualMemory, NULL);
  }
  free_buffer(device, physical);
  free_buffer(device, upload);
  free_buffer(device, output);
  vkDestroyPipeline(device, pipelines[2], NULL);
  vkDestroySampler(device, sampler, NULL);
  vkDestroyDescriptorPool(device, pool, NULL);
  vkDestroyPipelineLayout(device, layout, NULL);
  vkDestroyDescriptorSetLayout(device, setLayout, NULL);
  vkDestroyCommandPool(device, commands, NULL);
  vkDestroyDevice(device, NULL);
  vkDestroyInstance(instance, NULL);
  return 0;
}
