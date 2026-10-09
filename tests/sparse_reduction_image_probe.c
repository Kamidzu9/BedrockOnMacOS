#define main texel_unused_main
#include "kosmickrisp_texel_probe.c"
#undef main
#include <math.h>

#define WIDTH 257u
#define HEIGHT 259u
#define LAYERS 2u
#define LEVELS 9u
#define PAGE 65536u
struct push {
  uint32_t width, height, lod, layer, offset, mode;
};
static uint32_t pattern(uint32_t page, uint32_t word) {
  return 0x80000000u | (page << 16) | word;
}
static void barrier(VkCommandBuffer cmd) {
  VkMemoryBarrier memory = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                            .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT,
                            .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT |
                                             VK_ACCESS_MEMORY_WRITE_BIT};
  vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                       VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 1, &memory, 0,
                       NULL, 0, NULL);
}
static int wrap_coordinate(int x, int size, unsigned mode) {
  if (mode == VK_SAMPLER_ADDRESS_MODE_REPEAT ||
      mode == VK_SAMPLER_ADDRESS_MODE_MIRRORED_REPEAT) {
    int period = mode == VK_SAMPLER_ADDRESS_MODE_REPEAT ? size : size * 2;
    x %= period;
    if (x < 0)
      x += period;
    if (x >= size)
      x = period - 1 - x;
    return x;
  }
  if (mode == VK_SAMPLER_ADDRESS_MODE_MIRROR_CLAMP_TO_EDGE && x < 0)
    x = -x - 1;
  if (mode == VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE ||
      mode == VK_SAMPLER_ADDRESS_MODE_MIRROR_CLAMP_TO_EDGE) {
    if (x < 0)
      x = 0;
    if (x >= size)
      x = size - 1;
  }
  return x;
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  setvbuf(stdout, NULL, _IONBF, 0);
  VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                           .apiVersion = VK_API_VERSION_1_3};
  VkInstanceCreateInfo ii = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
                             .pApplicationInfo = &app};
  VkInstance instance;
  CHECK(vkCreateInstance(&ii, NULL, &instance));
  uint32_t one = 1;
  VkPhysicalDevice gpu;
  CHECK(vkEnumeratePhysicalDevices(instance, &one, &gpu));
  VkPhysicalDeviceFeatures caps;
  vkGetPhysicalDeviceFeatures(gpu, &caps);
  if (caps.sparseBinding || caps.sparseResidencyImage2D ||
      caps.shaderResourceResidency) {
    fprintf(stderr, "Private capabilities exposed\n");
    return 1;
  }
  float priority[2] = {1, 1};
  VkDeviceQueueCreateInfo qi = {.sType =
                                    VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
                                .queueFamilyIndex = 0,
                                .queueCount = getenv("KK_IMAGE_REJECT") ? 1 : 2,
                                .pQueuePriorities = priority};
  VkPhysicalDeviceVulkan12Features f12 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
      .bufferDeviceAddress = VK_TRUE,
      .timelineSemaphore = VK_TRUE};
  VkPhysicalDeviceFeatures features = {.shaderInt64 = VK_TRUE};
  VkDeviceCreateInfo di = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                           .pNext = &f12,
                           .queueCreateInfoCount = 1,
                           .pQueueCreateInfos = &qi,
                           .pEnabledFeatures = &features};
  VkDevice device;
  CHECK(vkCreateDevice(gpu, &di, NULL, &device));
  VkQueue queue;
  vkGetDeviceQueue(device, 0, 0, &queue);
  VkImageCreateInfo image_info = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
      .flags = VK_IMAGE_CREATE_SPARSE_BINDING_BIT |
               VK_IMAGE_CREATE_SPARSE_RESIDENCY_BIT |
               VK_IMAGE_CREATE_SPARSE_ALIASED_BIT,
      .imageType = VK_IMAGE_TYPE_2D,
      .format = VK_FORMAT_R32_UINT,
      .extent = {WIDTH, HEIGHT, 1},
      .mipLevels = LEVELS,
      .arrayLayers = LAYERS,
      .samples = VK_SAMPLE_COUNT_1_BIT,
      .tiling = VK_IMAGE_TILING_OPTIMAL,
      .usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_STORAGE_BIT |
               VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
               VK_IMAGE_USAGE_TRANSFER_DST_BIT};
  VkImage image;
  if (getenv("KK_IMAGE_REJECT")) {
    VkResult result = vkCreateImage(device, &image_info, NULL, &image);
    if (result != VK_ERROR_FEATURE_NOT_PRESENT)
      return 1;
    printf("IMAGE default-off PASS\n");
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    return 0;
  }
  CHECK(vkCreateImage(device, &image_info, NULL, &image));
  VkMemoryRequirements req;
  vkGetImageMemoryRequirements(device, image, &req);
  VkSparseImageMemoryRequirements sparse;
  uint32_t count = 1;
  vkGetImageSparseMemoryRequirements(device, image, &count, &sparse);
  if (count != 1 || req.alignment != PAGE || req.size != 24u * PAGE ||
      sparse.imageMipTailFirstLod != 2 ||
      sparse.imageMipTailOffset != 11u * PAGE ||
      sparse.imageMipTailStride != 12u * PAGE ||
      sparse.imageMipTailSize != PAGE ||
      sparse.formatProperties.imageGranularity.width != 128 ||
      sparse.formatProperties.imageGranularity.height != 128) {
    fprintf(stderr, "Unexpected layout %llu %llu tail=%u %llu %llu %llu\n",
            (unsigned long long)req.size, (unsigned long long)req.alignment,
            sparse.imageMipTailFirstLod,
            (unsigned long long)sparse.imageMipTailOffset,
            (unsigned long long)sparse.imageMipTailStride,
            (unsigned long long)sparse.imageMipTailSize);
    return 1;
  }
  struct allocation physical =
      make_buffer_size(gpu, device,
                       VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                           VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT,
                       req.size);
  for (unsigned p = 0; p < 24; p++)
    for (unsigned i = 0; i < PAGE / 4; i++)
      physical.data[p * PAGE / 4 + i] = pattern(p, i);
  VkSparseImageMemoryBind binds[22];
  VkSparseMemoryBind tails[2];
  unsigned nb = 0;
  int pages[24];
  for (unsigned p = 0; p < 24; p++)
    pages[p] = (p * 7) % 24;
  pages[1] = pages[0];
  pages[2] = -1;
  for (unsigned layer = 0; layer < 2; layer++) {
    unsigned page = layer * 12;
    for (unsigned l = 0; l < 2; l++) {
      unsigned w = WIDTH >> l, h = HEIGHT >> l;
      for (unsigned y = 0; y < h; y += 128)
        for (unsigned x = 0; x < w; x += 128, page++) {
          binds[nb++] = (VkSparseImageMemoryBind){
              .subresource = {VK_IMAGE_ASPECT_COLOR_BIT, l, layer},
              .offset = {(int)x, (int)y, 0},
              .extent = {w - x < 128 ? w - x : 128, h - y < 128 ? h - y : 128,
                         1},
              .memory = pages[page] < 0 ? VK_NULL_HANDLE : physical.memory,
              .memoryOffset =
                  pages[page] < 0 ? 0 : (VkDeviceSize)pages[page] * PAGE};
        }
    }
    tails[layer] = (VkSparseMemoryBind){
        .resourceOffset = (VkDeviceSize)(layer * 12 + 11) * PAGE,
        .size = PAGE,
        .memory = physical.memory,
        .memoryOffset = (VkDeviceSize)pages[layer * 12 + 11] * PAGE};
  }
  VkSparseImageMemoryBindInfo bi = {
      .image = image, .bindCount = nb, .pBinds = binds};
  VkSparseImageOpaqueMemoryBindInfo oi = {
      .image = image, .bindCount = 2, .pBinds = tails};
  VkBindSparseInfo bind_info = {.sType = VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,
                                .imageBindCount = 1,
                                .pImageBinds = &bi,
                                .imageOpaqueBindCount = 1,
                                .pImageOpaqueBinds = &oi};
  VkImageViewCreateInfo vi = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
      .image = image,
      .viewType = VK_IMAGE_VIEW_TYPE_2D_ARRAY,
      .format = VK_FORMAT_R32_UINT,
      .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, LEVELS, 0, LAYERS}};
  VkImageView view;
  CHECK(vkCreateImageView(device, &vi, NULL, &view));
  VkSamplerCreateInfo si = {
      .sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO,
      .magFilter = VK_FILTER_NEAREST,
      .minFilter = VK_FILTER_NEAREST,
      .mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST,
      .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
      .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
      .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
      .maxLod = LEVELS};
  VkSampler sampler;
  CHECK(vkCreateSampler(device, &si, NULL, &sampler));
  unsigned total = 0;
  for (unsigned l = 0; l < LEVELS; l++)
    total += (WIDTH >> l ? WIDTH >> l : 1) * (HEIGHT >> l ? HEIGHT >> l : 1) *
             LAYERS;
  struct allocation output = make_buffer_size(
      gpu, device, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, total * 6 * 4);
  memset(output.data, 0xcc, total * 6 * 4);
  VkDescriptorSetLayoutBinding bindings[3] = {
      {.binding = 0,
       .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 1,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 2,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT}};
  VkDescriptorSetLayoutCreateInfo li = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 3,
      .pBindings = bindings};
  VkDescriptorSetLayout set_layout;
  CHECK(vkCreateDescriptorSetLayout(device, &li, NULL, &set_layout));
  VkPushConstantRange push_range = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT,
                                    .size = sizeof(struct push)};
  VkPipelineLayoutCreateInfo pli = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &set_layout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &push_range};
  VkPipelineLayout layout;
  CHECK(vkCreatePipelineLayout(device, &pli, NULL, &layout));
  VkPipeline pipeline = make_pipeline(device, layout, argv[1], "sparse-image");
  VkPipeline store_pipeline =
      make_pipeline(device, layout, argv[1], "sparse-image-store");
  VkDescriptorPoolSize sizes[3] = {
      {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1},
      {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1},
      {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 1}};
  VkDescriptorPoolCreateInfo pi = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 1,
      .poolSizeCount = 3,
      .pPoolSizes = sizes};
  VkDescriptorPool pool;
  CHECK(vkCreateDescriptorPool(device, &pi, NULL, &pool));
  VkDescriptorSetAllocateInfo ai = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
      .descriptorPool = pool,
      .descriptorSetCount = 1,
      .pSetLayouts = &set_layout};
  VkDescriptorSet set;
  CHECK(vkAllocateDescriptorSets(device, &ai, &set));
  VkDescriptorImageInfo image_desc = {sampler, view, VK_IMAGE_LAYOUT_GENERAL};
  VkDescriptorBufferInfo out_desc = {output.buffer, 0, VK_WHOLE_SIZE};
  VkWriteDescriptorSet writes[3] = {
      {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
       .dstSet = set,
       .dstBinding = 0,
       .descriptorCount = 1,
       .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
       .pImageInfo = &image_desc},
      {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
       .dstSet = set,
       .dstBinding = 1,
       .descriptorCount = 1,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
       .pBufferInfo = &out_desc},
      {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
       .dstSet = set,
       .dstBinding = 2,
       .descriptorCount = 1,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,
       .pImageInfo = &image_desc}};
  vkUpdateDescriptorSets(device, 3, writes, 0, NULL);
  VkCommandPoolCreateInfo ci = {.sType =
                                    VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
                                .queueFamilyIndex = 0};
  VkCommandPool commands;
  CHECK(vkCreateCommandPool(device, &ci, NULL, &commands));
  VkCommandBufferAllocateInfo cai = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
      .commandPool = commands,
      .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY,
      .commandBufferCount = 1};
  VkCommandBuffer cmd;
  CHECK(vkAllocateCommandBuffers(device, &cai, &cmd));
  VkCommandBufferBeginInfo begin = {
      .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
  vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1,
                          &set, 0, NULL);
  unsigned off = 0;
  for (unsigned l = 0; l < LEVELS; l++)
    for (unsigned layer = 0; layer < LAYERS; layer++) {
      struct push pc = {WIDTH >> l ? WIDTH >> l : 1,
                        HEIGHT >> l ? HEIGHT >> l : 1, l, layer, off};
      vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                         sizeof(pc), &pc);
      vkCmdDispatch(cmd, (pc.width * pc.height + 63) / 64, 1, 1);
      off += pc.width * pc.height * 6;
    }
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  CHECK(vkQueueBindSparse(queue, 1, &bind_info, VK_NULL_HANDLE));
  VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                         .commandBufferCount = 1,
                         .pCommandBuffers = &cmd};
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned bad = 0, checked = 0;
  off = 0;
  for (unsigned l = 0; l < LEVELS; l++)
    for (unsigned layer = 0; layer < LAYERS; layer++) {
      unsigned w = WIDTH >> l ? WIDTH >> l : 1,
               h = HEIGHT >> l ? HEIGHT >> l : 1;
      unsigned mip_offset = l == 0 ? 0 : l == 1 ? 9 * PAGE : 11 * PAGE;
      if (l > 2)
        for (unsigned j = 2; j < l; j++)
          mip_offset += (WIDTH >> j ? WIDTH >> j : 1) *
                        (HEIGHT >> j ? HEIGHT >> j : 1) * 4;
      for (unsigned y = 0; y < h; y++)
        for (unsigned x = 0; x < w; x++) {
          unsigned byte =
              layer * 12 * PAGE + mip_offset +
              (l < 2 ? ((y / 128) * ((w + 127) / 128) + x / 128) * PAGE +
                           ((y % 128) * 128 + x % 128) * 4
                     : (y * w + x) * 4);
          int p = pages[byte / PAGE];
          uint32_t expected[6] = {p < 0 ? 0 : pattern(p, (byte % PAGE) / 4),
                                  0,
                                  0,
                                  1,
                                  p < 0 ? 1 : 0,
                                  p < 0 ? 0 : 1};
          if (x == 0 && y == 0) {
            expected[0] = w;
            expected[1] = h;
            expected[2] = LAYERS;
            expected[3] = LEVELS;
          }
          unsigned index = off + (y * w + x) * 6;
          for (unsigned c = 0; c < 6; c++, checked++)
            if (output.data[index + c] != expected[c]) {
              if (!bad)
                fprintf(stderr,
                        "FIRST lod=%u layer=%u xy=%u,%u c=%u actual=%08x "
                        "expected=%08x\n",
                        l, layer, x, y, c, output.data[index + c], expected[c]);
              bad++;
            }
        }
      off += w * h * 6;
    }
  printf("IMAGE fetch-alias-miptail %s checked=%u bad=%u\n",
         bad ? "FAIL" : "PASS", checked, bad);
  VkPipeline sample_pipeline =
      make_pipeline(device, layout, argv[1], "sparse-image-sample");
  for (unsigned u = 0; u < 5; ++u)
    for (unsigned v = 0; v < 5; ++v) {
      VkSamplerCreateInfo point_info = si;
      point_info.addressModeU = u;
      point_info.addressModeV = v;
      point_info.borderColor = VK_BORDER_COLOR_INT_OPAQUE_WHITE;
      VkSampler point_sampler;
      CHECK(vkCreateSampler(device, &point_info, NULL, &point_sampler));
      image_desc.sampler = point_sampler;
      vkUpdateDescriptorSets(device, 1, writes, 0, NULL);
      unsigned point_bad = 0, point_checked = 0;
      for (unsigned lod = 0; lod < 2; ++lod) {
        CHECK(vkResetCommandPool(device, commands, 0));
        CHECK(vkBeginCommandBuffer(cmd, &begin));
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, sample_pipeline);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0,
                                1, &set, 0, NULL);
        struct push point_push = {327, 329, lod, 0, 0, 0};
        vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                           sizeof(point_push), &point_push);
        vkCmdDispatch(cmd, (327 * 329 + 63) / 64, 1, 1);
        barrier(cmd);
        CHECK(vkEndCommandBuffer(cmd));
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        for (unsigned j = 0; j < 329; ++j)
          for (unsigned i = 0; i < 327; ++i) {
            int w = WIDTH >> lod, h = HEIGHT >> lod;
            int x = (int)floorf((((float)i - 64.0f + 0.25f) / 257.0f) * w);
            int y = (int)floorf((((float)j - 64.0f + 0.25f) / 259.0f) * h);
            x = wrap_coordinate(x, w, u);
            y = wrap_coordinate(y, h, v);
            uint32_t expected[6] = {1, 0, 0, 1, 0, 1};
            if (x >= 0 && y >= 0 && x < w && y < h) {
              unsigned offset =
                  (lod ? 9 * PAGE : 0) +
                  ((y / 128) * ((w + 127) / 128) + x / 128) * PAGE +
                  ((y % 128) * 128 + x % 128) * 4;
              int p = pages[offset / PAGE];
              expected[0] = p < 0 ? 0 : pattern(p, (offset % PAGE) / 4);
              expected[1] = expected[2] = 0;
              expected[4] = p < 0 ? 1 : 0;
              expected[5] = p < 0 ? 0 : 1;
            }
            unsigned out = (j * 327 + i) * 6;
            for (unsigned c = 0; c < 6; ++c) {
              if (output.data[out + c] != expected[c]) {
                if (!point_bad)
                  fprintf(stderr,
                          "FIRST point u=%u v=%u lod=%u xy=%u,%u c=%u "
                          "actual=%08x expected=%08x\n",
                          u, v, lod, i, j, c, output.data[out + c],
                          expected[c]);
                ++point_bad;
              }
              ++point_checked;
            }
          }
      }
      printf("IMAGE point-sample-u%u-v%u %s checked=%u bad=%u\n", u, v,
             point_bad ? "FAIL" : "PASS", point_checked, point_bad);
      bad += point_bad;
      vkDestroySampler(device, point_sampler, NULL);
    }
  image_desc.sampler = sampler;
  vkUpdateDescriptorSets(device, 1, writes, 0, NULL);
  vkDestroyPipeline(device, sample_pipeline, NULL);
  VkImageViewUsageCreateInfo sampled_usage = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_USAGE_CREATE_INFO,
      .usage = VK_IMAGE_USAGE_SAMPLED_BIT};
  VkImageViewCreateInfo subset_info = vi;
  subset_info.pNext = &sampled_usage;
  subset_info.subresourceRange =
      (VkImageSubresourceRange){VK_IMAGE_ASPECT_COLOR_BIT, 1, 8, 1, 1};
  subset_info.components =
      (VkComponentMapping){VK_COMPONENT_SWIZZLE_A, VK_COMPONENT_SWIZZLE_R,
                           VK_COMPONENT_SWIZZLE_ONE, VK_COMPONENT_SWIZZLE_ZERO};
  VkImageView subset;
  CHECK(vkCreateImageView(device, &subset_info, NULL, &subset));
  image_desc.imageView = subset;
  vkUpdateDescriptorSets(device, 1, writes, 0, NULL);
  VkPipeline offset_pipeline =
      make_pipeline(device, layout, argv[1], "sparse-image-offset");
  CHECK(vkResetCommandPool(device, commands, 0));
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, offset_pipeline);
  vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1,
                          &set, 0, NULL);
  struct push offset_push = {17, 19, 0, 0, 0, 0};
  vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                     sizeof(offset_push), &offset_push);
  vkCmdDispatch(cmd, (17 * 19 + 63) / 64, 1, 1);
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned offset_bad = 0;
  for (unsigned j = 0; j < 19; ++j)
    for (unsigned i = 0; i < 17; ++i) {
      uint32_t expected[6] = {1,
                              j < 7 ? 0
                                    : pattern(pages[21], (j - 7) * 128 + i + 7),
                              1,
                              0,
                              j < 7 ? 1 : 0,
                              j < 7 ? 0 : 1};
      if (i == 0 && j == 0) {
        expected[0] = 128;
        expected[1] = 129;
        expected[2] = 1;
        expected[3] = 8;
      }
      unsigned n = (j * 17 + i) * 6;
      for (unsigned c = 0; c < 6; ++c)
        if (output.data[n + c] != expected[c]) {
          if (!offset_bad)
            fprintf(stderr,
                    "FIRST offset xy=%u,%u c=%u actual=%08x expected=%08x\n", i,
                    j, c, output.data[n + c], expected[c]);
          ++offset_bad;
        }
    }
  printf("IMAGE array-offset-subview-swizzle %s checked=%u bad=%u\n",
         offset_bad ? "FAIL" : "PASS", 17 * 19 * 6, offset_bad);
  bad += offset_bad;
  image_desc.imageView = view;
  vkUpdateDescriptorSets(device, 1, writes, 0, NULL);
  vkDestroyPipeline(device, offset_pipeline, NULL);
  vkDestroyImageView(device, subset, NULL);

  CHECK(vkResetCommandPool(device, commands, 0));
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, store_pipeline);
  vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1,
                          &set, 0, NULL);
  struct push pc = {128, 128, 0, 0, 0, 0};
  vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(pc),
                     &pc);
  vkCmdDispatch(cmd, 256, 1, 1);
  barrier(cmd);
  pc.mode = 1;
  vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(pc),
                     &pc);
  vkCmdDispatch(cmd, 256, 1, 1);
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned store_bad = 0;
  for (unsigned i = 0; i < 128 * 128; i++) {
    uint32_t expected[6] = {
        0x60000000u + i, 0x60000007u + i, 0x6000000bu + i, 0, 0, 0};
    for (unsigned c = 0; c < 6; c++)
      if (output.data[i * 6 + c] != expected[c]) {
        if (!store_bad)
          fprintf(stderr, "FIRST store i=%u c=%u actual=%08x expected=%08x\n",
                  i, c, output.data[i * 6 + c], expected[c]);
        store_bad++;
      }
    if (physical.data[pages[0] * PAGE / 4 + i] != expected[2])
      store_bad++;
  }
  printf("IMAGE stores-atomic-alias %s checked=%u bad=%u\n",
         store_bad ? "FAIL" : "PASS", 128 * 128 * 7, store_bad);
  bad += store_bad;
  pages[1] = 7;
  binds[1].memoryOffset = 7u * PAGE;
  CHECK(vkQueueBindSparse(queue, 1, &bind_info, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  const unsigned pitch = 149, rows = 19;
  struct allocation upload = make_buffer_size(
      gpu, device, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, pitch * rows * 2 * 4);
  struct allocation download = make_buffer_size(
      gpu, device, VK_BUFFER_USAGE_TRANSFER_DST_BIT, pitch * rows * 2 * 4);
  for (unsigned i = 0; i < pitch * rows * 2; ++i)
    upload.data[i] = 0xa0000000u + i;
  memset(download.data, 0xcc, pitch * rows * 2 * 4);
  VkBufferImageCopy region = {
      .bufferOffset = 0,
      .bufferRowLength = pitch,
      .bufferImageHeight = rows,
      .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 2},
      .imageOffset = {120, 120, 0},
      .imageExtent = {137, 15, 1}};
  CHECK(vkResetCommandPool(device, commands, 0));
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  vkCmdCopyBufferToImage(cmd, upload.buffer, image, VK_IMAGE_LAYOUT_GENERAL, 1,
                         &region);
  barrier(cmd);
  vkCmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_GENERAL, download.buffer,
                         1, &region);
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned transfer_bad = 0, transfer_checked = 0;
  for (unsigned layer = 0; layer < 2; ++layer)
    for (unsigned y = 0; y < rows; ++y)
      for (unsigned x = 0; x < pitch; ++x) {
        unsigned i = (layer * rows + y) * pitch + x;
        uint32_t expected = x < 137 && y < 15 ? upload.data[i] : 0xcccccccc;
        if (layer == 0 && y < 8 && x == 136)
          expected = 0;
        if (download.data[i] != expected) {
          if (!transfer_bad)
            fprintf(stderr, "FIRST transfer i=%u actual=%08x expected=%08x\n",
                    i, download.data[i], expected);
          ++transfer_bad;
        }
        ++transfer_checked;
      }
  printf("IMAGE tile-crossing-transfer %s checked=%u bad=%u\n",
         transfer_bad ? "FAIL" : "PASS", transfer_checked, transfer_bad);
  bad += transfer_bad;

  VkImageCreateInfo dense_info = image_info;
  dense_info.flags = 0;
  dense_info.extent = (VkExtent3D){137, 15, 1};
  dense_info.mipLevels = 1;
  dense_info.usage =
      VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
  VkImage dense;
  CHECK(vkCreateImage(device, &dense_info, NULL, &dense));
  VkMemoryRequirements dense_req;
  vkGetImageMemoryRequirements(device, dense, &dense_req);
  VkPhysicalDeviceMemoryProperties mem_props;
  vkGetPhysicalDeviceMemoryProperties(gpu, &mem_props);
  unsigned mt = 0;
  while (!(dense_req.memoryTypeBits & (1u << mt)))
    ++mt;
  VkMemoryAllocateInfo mem_info = {.sType =
                                       VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                                   .allocationSize = dense_req.size,
                                   .memoryTypeIndex = mt};
  VkDeviceMemory dense_mem;
  CHECK(vkAllocateMemory(device, &mem_info, NULL, &dense_mem));
  CHECK(vkBindImageMemory(device, dense, dense_mem, 0));
  VkImageCopy image_copy = {
      .srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 2},
      .srcOffset = {120, 120, 0},
      .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 2},
      .extent = {137, 15, 1}};
  CHECK(vkResetCommandPool(device, commands, 0));
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  VkImageMemoryBarrier image_barrier = {
      .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
      .dstAccessMask =
          VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT,
      .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED,
      .newLayout = VK_IMAGE_LAYOUT_GENERAL,
      .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
      .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
      .image = dense,
      .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 2}};
  vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                       VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1,
                       &image_barrier);
  vkCmdCopyImage(cmd, image, VK_IMAGE_LAYOUT_GENERAL, dense,
                 VK_IMAGE_LAYOUT_GENERAL, 1, &image_copy);
  barrier(cmd);
  image_copy.srcOffset = (VkOffset3D){0, 0, 0};
  image_copy.dstOffset = (VkOffset3D){0, 160, 0};
  vkCmdCopyImage(cmd, dense, VK_IMAGE_LAYOUT_GENERAL, image,
                 VK_IMAGE_LAYOUT_GENERAL, 1, &image_copy);
  barrier(cmd);
  region.imageOffset = (VkOffset3D){0, 160, 0};
  vkCmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_GENERAL, download.buffer,
                         1, &region);
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned image_bad = 0;
  for (unsigned layer = 0; layer < 2; ++layer)
    for (unsigned y = 0; y < 15; ++y)
      for (unsigned x = 0; x < 137; ++x) {
        unsigned i = (layer * rows + y) * pitch + x;
        uint32_t expected = upload.data[i];
        if (layer == 0 && y < 8 && x == 136)
          expected = 0;
        if (download.data[i] != expected) {
          if (!image_bad)
            fprintf(stderr, "FIRST image-copy i=%u actual=%08x expected=%08x\n",
                    i, download.data[i], expected);
          ++image_bad;
        }
      }
  printf("IMAGE dense-image-roundtrip %s checked=%u bad=%u\n",
         image_bad ? "FAIL" : "PASS", 137 * 15 * 2, image_bad);
  bad += image_bad;

  CHECK(vkResetCommandPool(device, commands, 0));
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  VkClearColorValue clear = {.uint32 = {0x12345678, 0, 0, 0}};
  VkImageSubresourceRange clear_range = {VK_IMAGE_ASPECT_COLOR_BIT, 3, 1, 1, 1};
  vkCmdClearColorImage(cmd, image, VK_IMAGE_LAYOUT_GENERAL, &clear, 1,
                       &clear_range);
  barrier(cmd);
  region = (VkBufferImageCopy){
      .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 3, 1, 1},
      .imageExtent = {32, 32, 1}};
  vkCmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_GENERAL, download.buffer,
                         1, &region);
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned clear_bad = 0;
  for (unsigned i = 0; i < 1024; ++i)
    if (download.data[i] != clear.uint32[0])
      ++clear_bad;
  unsigned tail = pages[23] * PAGE / 4;
  for (unsigned i = 0; i < PAGE / 4; ++i) {
    uint32_t expected =
        i >= 4096 && i < 5120 ? clear.uint32[0] : pattern(pages[23], i);
    if (physical.data[tail + i] != expected)
      ++clear_bad;
  }
  printf("IMAGE mip-tail-clear %s checked=%u bad=%u\n",
         clear_bad ? "FAIL" : "PASS", 1024 + PAGE / 4, clear_bad);
  bad += clear_bad;
  vkDestroyImage(device, dense, NULL);
  vkFreeMemory(device, dense_mem, NULL);
  free_buffer(device, upload);
  free_buffer(device, download);
  VkQueue binding_queue;
  vkGetDeviceQueue(device, 0, 1, &binding_queue);
  VkSemaphoreTypeCreateInfo timeline_type = {
      .sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO,
      .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
  VkSemaphoreCreateInfo sem_info = {.sType =
                                        VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO,
                                    .pNext = &timeline_type};
  VkSemaphore gate, ready;
  CHECK(vkCreateSemaphore(device, &sem_info, NULL, &gate));
  CHECK(vkCreateSemaphore(device, &sem_info, NULL, &ready));
  CHECK(vkResetCommandPool(device, commands, 0));
  CHECK(vkBeginCommandBuffer(cmd, &begin));
  vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
  vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1,
                          &set, 0, NULL);
  pc = (struct push){128, 128, 0, 0, 0, 0};
  vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(pc),
                     &pc);
  vkCmdDispatch(cmd, 256, 1, 1);
  barrier(cmd);
  CHECK(vkEndCommandBuffer(cmd));
  VkSparseImageMemoryBind remap = binds[0];
  remap.memoryOffset = 2u * PAGE;
  VkSparseImageMemoryBindInfo remap_info = {
      .image = image, .bindCount = 1, .pBinds = &remap};
  uint64_t gate_value = 1, ready_value = 1;
  VkTimelineSemaphoreSubmitInfo timeline_submit = {
      .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
      .waitSemaphoreValueCount = 1,
      .pWaitSemaphoreValues = &gate_value,
      .signalSemaphoreValueCount = 1,
      .pSignalSemaphoreValues = &ready_value};
  VkBindSparseInfo delayed = {.sType = VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,
                              .pNext = &timeline_submit,
                              .waitSemaphoreCount = 1,
                              .pWaitSemaphores = &gate,
                              .signalSemaphoreCount = 1,
                              .pSignalSemaphores = &ready,
                              .imageBindCount = 1,
                              .pImageBinds = &remap_info};
  CHECK(vkQueueBindSparse(binding_queue, 1, &delayed, VK_NULL_HANDLE));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned delayed_bad = 0;
  for (unsigned i = 1; i < 128 * 128; ++i)
    if (output.data[i * 6] != physical.data[i])
      ++delayed_bad;
  printf("IMAGE delayed-map-old-page %s checked=%u bad=%u\n",
         delayed_bad ? "FAIL" : "PASS", 128 * 128 - 1, delayed_bad);
  bad += delayed_bad;
  memset(output.data, 0xcc, total * 6 * 4);
  VkPipelineStageFlags wait_stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
  VkTimelineSemaphoreSubmitInfo compute_timeline = {
      .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
      .waitSemaphoreValueCount = 1,
      .pWaitSemaphoreValues = &ready_value};
  VkSubmitInfo waiting = submit;
  waiting.pNext = &compute_timeline;
  waiting.waitSemaphoreCount = 1;
  waiting.pWaitSemaphores = &ready;
  waiting.pWaitDstStageMask = &wait_stage;
  CHECK(vkQueueSubmit(queue, 1, &waiting, VK_NULL_HANDLE));
  uint64_t counter;
  CHECK(vkGetSemaphoreCounterValue(device, ready, &counter));
  if (counter != 0 || output.data[6] != 0xcccccccc) {
    fprintf(stderr, "Binding advanced before timeline wait\n");
    return 1;
  }
  VkSemaphoreSignalInfo signal = {.sType =
                                      VK_STRUCTURE_TYPE_SEMAPHORE_SIGNAL_INFO,
                                  .semaphore = gate,
                                  .value = 1};
  CHECK(vkSignalSemaphore(device, &signal));
  CHECK(vkQueueWaitIdle(queue));
  CHECK(vkQueueWaitIdle(binding_queue));
  unsigned remap_bad = 0;
  for (unsigned i = 1; i < 128 * 128; ++i) {
    if (output.data[i * 6] != physical.data[2 * PAGE / 4 + i] ||
        output.data[i * 6 + 4] != 0 || output.data[i * 6 + 5] != 1)
      ++remap_bad;
  }
  printf("IMAGE delayed-map-new-page %s checked=%u bad=%u\n",
         remap_bad ? "FAIL" : "PASS", (128 * 128 - 1) * 3, remap_bad);
  bad += remap_bad;
  remap.memory = VK_NULL_HANDLE;
  remap.memoryOffset = 0;
  delayed.pNext = NULL;
  delayed.waitSemaphoreCount = 0;
  delayed.signalSemaphoreCount = 0;
  CHECK(vkQueueBindSparse(binding_queue, 1, &delayed, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(binding_queue));
  CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
  CHECK(vkQueueWaitIdle(queue));
  unsigned unmap_bad = 0;
  for (unsigned i = 1; i < 128 * 128; ++i) {
    if (output.data[i * 6] != 0 || output.data[i * 6 + 3] != 1 ||
        output.data[i * 6 + 4] != 1 || output.data[i * 6 + 5] != 0)
      ++unmap_bad;
  }
  printf("IMAGE queued-unmap %s checked=%u bad=%u\n",
         unmap_bad ? "FAIL" : "PASS", (128 * 128 - 1) * 4, unmap_bad);
  bad += unmap_bad;
  vkDestroySemaphore(device, gate, NULL);
  vkDestroySemaphore(device, ready, NULL);
  vkDestroyPipeline(device, store_pipeline, NULL);
  vkDestroyCommandPool(device, commands, NULL);
  vkDestroyDescriptorPool(device, pool, NULL);
  vkDestroyPipeline(device, pipeline, NULL);
  vkDestroyPipelineLayout(device, layout, NULL);
  vkDestroyDescriptorSetLayout(device, set_layout, NULL);
  vkDestroySampler(device, sampler, NULL);
  vkDestroyImageView(device, view, NULL);
  vkDestroyImage(device, image, NULL);
  free_buffer(device, output);
  free_buffer(device, physical);
  vkDestroyDevice(device, NULL);
  vkDestroyInstance(instance, NULL);
  return bad ? 1 : 0;
}
