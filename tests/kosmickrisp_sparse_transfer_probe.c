#define main texel_unused_main
#include "kosmickrisp_texel_probe.c"
#undef main
#include <stdbool.h>

#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define PAGE 65536u
#define SIZE (3u * PAGE)

static void barrier(VkCommandBuffer command) {
  VkMemoryBarrier memory = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                            .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT,
                            .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT |
                                             VK_ACCESS_MEMORY_WRITE_BIT};
  vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                       VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 1, &memory, 0,
                       NULL, 0, NULL);
}

static uint8_t read_virtual(const uint8_t *physical, const int map[3],
                            unsigned offset) {
  return map[offset / PAGE] < 0
             ? 0
             : physical[map[offset / PAGE] * PAGE + offset % PAGE];
}

static void write_virtual(uint8_t *physical, const int map[3], unsigned offset,
                          uint8_t value) {
  if (map[offset / PAGE] >= 0)
    physical[map[offset / PAGE] * PAGE + offset % PAGE] = value;
}

static unsigned compare(const uint8_t *actual, const uint8_t *expected,
                        unsigned size, const char *label) {
  unsigned bad = 0;
  for (unsigned i = 0; i < size; ++i)
    if (actual[i] != expected[i]) {
      if (!bad)
        fprintf(stderr, "%s offset=%u actual=%02x expected=%02x\n", label, i,
                actual[i], expected[i]);
      ++bad;
    }
  return bad;
}

static void copy(VkCommandBuffer command, VkBuffer src, VkBuffer dst,
                 unsigned a, unsigned b, unsigned n, bool modern) {
  if (modern) {
    VkBufferCopy2 region = {.sType = VK_STRUCTURE_TYPE_BUFFER_COPY_2,
                            .srcOffset = a,
                            .dstOffset = b,
                            .size = n};
    VkCopyBufferInfo2 info = {.sType = VK_STRUCTURE_TYPE_COPY_BUFFER_INFO_2,
                              .srcBuffer = src,
                              .dstBuffer = dst,
                              .regionCount = 1,
                              .pRegions = &region};
    vkCmdCopyBuffer2(command, &info);
  } else {
    VkBufferCopy region = {a, b, n};
    vkCmdCopyBuffer(command, src, dst, 1, &region);
  }
}

struct image_case {
  VkFormat format;
  VkImageAspectFlags aspect;
  VkImageType type;
  unsigned width, height, depth, layers, mip, block_w, block_h, bytes;
  const char *name;
};

static VkImage make_image(VkPhysicalDevice gpu, VkDevice device,
                          const struct image_case *test,
                          VkDeviceMemory *memory) {
  VkImageCreateInfo info = {.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
                            .imageType = test->type,
                            .format = test->format,
                            .extent = {test->width << test->mip,
                                       test->height << test->mip, test->depth},
                            .mipLevels = test->mip + 1,
                            .arrayLayers = test->layers,
                            .samples = VK_SAMPLE_COUNT_1_BIT,
                            .tiling = VK_IMAGE_TILING_OPTIMAL,
                            .usage = VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                                     VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                            .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED};
  VkImage image;
  CHECK(vkCreateImage(device, &info, NULL, &image));
  VkMemoryRequirements req;
  vkGetImageMemoryRequirements(device, image, &req);
  VkPhysicalDeviceMemoryProperties props;
  vkGetPhysicalDeviceMemoryProperties(gpu, &props);
  unsigned type = 0;
  while (type < props.memoryTypeCount && !(req.memoryTypeBits & (1u << type)))
    ++type;
  if (type == props.memoryTypeCount)
    exit(1);
  VkMemoryAllocateInfo allocation = {.sType =
                                         VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                                     .allocationSize = req.size,
                                     .memoryTypeIndex = type};
  CHECK(vkAllocateMemory(device, &allocation, NULL, memory));
  CHECK(vkBindImageMemory(device, image, *memory, 0));
  return image;
}

int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  setvbuf(stdout, NULL, _IONBF, 0);
  VkApplicationInfo application = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                                   .apiVersion = VK_API_VERSION_1_3};
  VkInstanceCreateInfo instance_info = {
      .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
      .pApplicationInfo = &application};
  VkInstance instance;
  CHECK(vkCreateInstance(&instance_info, NULL, &instance));
  unsigned count = 1;
  VkPhysicalDevice gpu;
  CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
  unsigned family = 0;
  float priorities[2] = {1, 1};
  VkDeviceQueueCreateInfo queue_info = {
      .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
      .queueFamilyIndex = family,
      .queueCount = 2,
      .pQueuePriorities = priorities};
  VkPhysicalDeviceVulkan12Features features = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
      .bufferDeviceAddress = VK_TRUE,
      .timelineSemaphore = VK_TRUE};
  VkDeviceCreateInfo device_info = {.sType =
                                        VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                                    .pNext = &features,
                                    .queueCreateInfoCount = 1,
                                    .pQueueCreateInfos = &queue_info};
  VkDevice device;
  CHECK(vkCreateDevice(gpu, &device_info, NULL, &device));
  VkQueue queue, binding_queue;
  vkGetDeviceQueue(device, family, 0, &queue);
  vkGetDeviceQueue(device, family, 1, &binding_queue);
  VkBufferUsageFlags usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT |
                             VK_BUFFER_USAGE_TRANSFER_DST_BIT |
                             VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT |
                             VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
  struct allocation backing[2] = {make_buffer_size(gpu, device, usage, SIZE),
                                  make_buffer_size(gpu, device, usage, SIZE)};
  struct allocation source = make_buffer_size(gpu, device, usage, SIZE);
  struct allocation readback = make_buffer_size(gpu, device, usage, SIZE);
  struct allocation capture = make_buffer_size(gpu, device, usage, SIZE);
  struct allocation restored = make_buffer_size(
      gpu, device, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, 256 * 4);
  VkBuffer sparse[2];
  for (unsigned i = 0; i < 2; ++i) {
    VkBufferCreateInfo info = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
                               .size = SIZE,
                               .usage = usage,
                               .flags = VK_BUFFER_CREATE_SPARSE_BINDING_BIT |
                                        VK_BUFFER_CREATE_SPARSE_RESIDENCY_BIT |
                                        VK_BUFFER_CREATE_SPARSE_ALIASED_BIT};
    CHECK(vkCreateBuffer(device, &info, NULL, &sparse[i]));
  }
  VkSemaphoreTypeCreateInfo timeline = {
      .sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO,
      .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
  VkSemaphoreCreateInfo semaphore_info = {
      .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &timeline};
  VkSemaphore mapped;
  CHECK(vkCreateSemaphore(device, &semaphore_info, NULL, &mapped));
  VkFenceCreateInfo fence_info = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
  VkFence fence;
  CHECK(vkCreateFence(device, &fence_info, NULL, &fence));
  VkDescriptorSetLayoutBinding binding = {
      .binding = 0,
      .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
      .descriptorCount = 1,
      .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT};
  VkDescriptorSetLayoutCreateInfo set_info = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 1,
      .pBindings = &binding};
  VkDescriptorSetLayout set_layout;
  CHECK(vkCreateDescriptorSetLayout(device, &set_info, NULL, &set_layout));
  VkPushConstantRange push_range = {.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT,
                                    .size = 8};
  VkPipelineLayoutCreateInfo layout_info = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &set_layout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &push_range};
  VkPipelineLayout layout;
  CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
  VkPipeline pipeline =
      make_pipeline(device, layout, argv[1], "sparse-transfer");
  VkDescriptorPoolSize pool_size = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
  VkDescriptorPoolCreateInfo pool_info = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 1,
      .poolSizeCount = 1,
      .pPoolSizes = &pool_size};
  VkDescriptorPool pool;
  CHECK(vkCreateDescriptorPool(device, &pool_info, NULL, &pool));
  VkDescriptorSetAllocateInfo set_allocate = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
      .descriptorPool = pool,
      .descriptorSetCount = 1,
      .pSetLayouts = &set_layout};
  VkDescriptorSet set;
  CHECK(vkAllocateDescriptorSets(device, &set_allocate, &set));
  VkDescriptorBufferInfo output_info = {.buffer = restored.buffer,
                                        .range = VK_WHOLE_SIZE};
  VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                                .dstSet = set,
                                .descriptorType =
                                    VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                .descriptorCount = 1,
                                .pBufferInfo = &output_info};
  vkUpdateDescriptorSets(device, 1, &write, 0, NULL);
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
  const struct image_case images[] = {
      {VK_FORMAT_R8_UINT, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_TYPE_2D, 31, 5, 1,
       1, 0, 1, 1, 1, "r8"},
      {VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_TYPE_2D,
       17, 4, 1, 2, 0, 1, 1, 4, "rgba-array"},
      {VK_FORMAT_R32_UINT, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_TYPE_3D, 17, 5,
       3, 1, 0, 1, 1, 4, "r32-3d"},
      {VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_TYPE_2D,
       15, 3, 1, 2, 1, 1, 1, 4, "rgba-mip"},
      {VK_FORMAT_BC1_RGBA_UNORM_BLOCK, VK_IMAGE_ASPECT_COLOR_BIT,
       VK_IMAGE_TYPE_2D, 28, 12, 1, 2, 0, 4, 4, 8, "bc1-array"},
      {VK_FORMAT_D32_SFLOAT, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_TYPE_2D, 17, 4,
       1, 1, 0, 1, 1, 4, "depth32"},
      {VK_FORMAT_D32_SFLOAT_S8_UINT, VK_IMAGE_ASPECT_STENCIL_BIT,
       VK_IMAGE_TYPE_2D, 31, 5, 1, 1, 0, 1, 1, 1, "stencil8"},
      {VK_FORMAT_D32_SFLOAT_S8_UINT, VK_IMAGE_ASPECT_DEPTH_BIT,
       VK_IMAGE_TYPE_2D, 17, 4, 1, 1, 0, 1, 1, 4, "depth32-stencil"},
  };
  uint8_t *expected[2] = {malloc(SIZE), malloc(SIZE)},
          *expected_read = malloc(SIZE), *expected_capture = malloc(SIZE);
  unsigned failures = 0;
  for (unsigned test = 0; test < 10 + ARRAY_SIZE(images); ++test) {
    int maps[2][3] = {{2, -1, 0}, {0, 2, 1}};
    if (test == 6)
      maps[0][0] = maps[0][2] = 0;
    if (test == 9) {
      maps[0][0] = 1;
      maps[0][1] = 0;
      maps[0][2] = -1;
    }
    if (test >= 10) {
      maps[1][0] = 1;
      maps[1][1] = -1;
      maps[1][2] = 2;
    }
    for (unsigned i = 0; i < SIZE; ++i) {
      ((uint8_t *)source.data)[i] = (uint8_t)(i * 131u + (i >> 8) * 17u + 0x23);
      for (unsigned b = 0; b < 2; ++b)
        expected[b][i] = ((uint8_t *)backing[b].data)[i] =
            (uint8_t)(i * 29u + (i >> 8) * 7u + 0x80 + b * 0x20);
    }
    memset(readback.data, 0xcd, SIZE);
    memset(expected_read, 0xcd, SIZE);
    memset(capture.data, 0xcd, SIZE);
    memset(expected_capture, 0xcd, SIZE);
    memset(restored.data, 0, 256 * 4);
    CHECK(vkResetCommandBuffer(command, 0));
    VkCommandBufferBeginInfo begin = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    CHECK(vkBeginCommandBuffer(command, &begin));
    uint32_t push[2] = {0xabc00000u + test, 256};
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0,
                            1, &set, 0, NULL);
    vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, 8,
                       push);
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory image_memory = VK_NULL_HANDLE;
    VkBuffer result = sparse[0];
    unsigned result_size = SIZE;
    if (test == 0) {
      copy(command, source.buffer, sparse[0], 0, 0, SIZE, false);
      for (unsigned i = 0; i < SIZE; ++i)
        write_virtual(expected[0], maps[0], i, ((uint8_t *)source.data)[i]);
    } else if (test == 1) {
      uint32_t value = 0x12345678;
      vkCmdFillBuffer(command, sparse[0], 16, VK_WHOLE_SIZE, value);
      for (unsigned i = 16; i < SIZE; ++i)
        write_virtual(expected[0], maps[0], i, ((uint8_t *)&value)[i % 4]);
    } else if (test == 2) {
      uint32_t update[8];
      for (unsigned i = 0; i < 8; ++i)
        update[i] = 0x76543210u + i;
      vkCmdUpdateBuffer(command, sparse[0], PAGE - 8, sizeof(update), update);
      for (unsigned i = 0; i < sizeof(update); ++i)
        write_virtual(expected[0], maps[0], PAGE - 8 + i,
                      ((uint8_t *)update)[i]);
      memset(update, 0, sizeof(update));
    } else if (test == 3) {
      copy(command, sparse[0], sparse[1], 0, 0, SIZE, true);
      result = sparse[1];
      for (unsigned i = 0; i < SIZE; ++i)
        write_virtual(expected[1], maps[1], i,
                      read_virtual(expected[0], maps[0], i));
    } else if (test == 4) {
      copy(command, source.buffer, sparse[0], 3, PAGE - 3, 11, true);
      for (unsigned i = 0; i < 11; ++i)
        write_virtual(expected[0], maps[0], PAGE - 3 + i,
                      ((uint8_t *)source.data)[3 + i]);
    } else if (test == 5) {
      VkBufferCopy regions[2] = {{8, 4, 24}, {64, 2 * PAGE + 12, 48}};
      vkCmdCopyBuffer(command, source.buffer, sparse[0], 2, regions);
      for (unsigned r = 0; r < 2; ++r)
        for (unsigned i = 0; i < regions[r].size; ++i)
          write_virtual(expected[0], maps[0], regions[r].dstOffset + i,
                        ((uint8_t *)source.data)[regions[r].srcOffset + i]);
    } else if (test == 6) {
      copy(command, source.buffer, sparse[0], 128, 0, 1024, true);
      for (unsigned i = 0; i < 1024; ++i)
        write_virtual(expected[0], maps[0], i,
                      ((uint8_t *)source.data)[128 + i]);
    } else if (test == 7) {
      copy(command, sparse[0], readback.buffer, 3, 7, SIZE - 16, true);
      for (unsigned i = 0; i < SIZE - 16; ++i)
        expected_read[7 + i] = read_virtual(expected[0], maps[0], 3 + i);
    } else if (test == 8) {
      uint32_t value = 0x99331155;
      vkCmdFillBuffer(command, sparse[0], SIZE - 16, 12, value);
      for (unsigned i = SIZE - 16; i < SIZE - 4; ++i)
        write_virtual(expected[0], maps[0], i, ((uint8_t *)&value)[i % 4]);
    } else if (test >= 10) {
      const struct image_case *shape = &images[test - 10];
      image = make_image(gpu, device, shape, &image_memory);
      VkImageMemoryBarrier transition = {
          .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
          .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED,
          .newLayout = VK_IMAGE_LAYOUT_GENERAL,
          .dstAccessMask =
              VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT,
          .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
          .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
          .image = image,
          .subresourceRange = {.aspectMask =
                                   shape->format == VK_FORMAT_D32_SFLOAT_S8_UINT
                                       ? VK_IMAGE_ASPECT_DEPTH_BIT |
                                             VK_IMAGE_ASPECT_STENCIL_BIT
                                       : shape->aspect,
                               .levelCount = shape->mip + 1,
                               .layerCount = shape->layers}};
      vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                           VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL,
                           1, &transition);
      unsigned row_blocks =
          (shape->width + shape->block_w - 1) / shape->block_w;
      unsigned rows = (shape->height + shape->block_h - 1) / shape->block_h;
      unsigned stride = (row_blocks + 2) * shape->bytes;
      unsigned slice_size = stride * (rows + 2);
      unsigned slices =
          shape->type == VK_IMAGE_TYPE_3D ? shape->depth : shape->layers;
      unsigned start = PAGE - 32;
      VkBufferImageCopy region = {
          .bufferOffset = start,
          .bufferRowLength = (row_blocks + 2) * shape->block_w,
          .bufferImageHeight = (rows + 2) * shape->block_h,
          .imageSubresource = {.aspectMask = shape->aspect,
                               .mipLevel = shape->mip,
                               .layerCount = shape->layers},
          .imageExtent = {shape->width, shape->height, shape->depth}};
      vkCmdCopyBufferToImage(command, sparse[0], image, VK_IMAGE_LAYOUT_GENERAL,
                             1, &region);
      barrier(command);
      vkCmdCopyImageToBuffer(command, image, VK_IMAGE_LAYOUT_GENERAL, sparse[1],
                             1, &region);
      barrier(command);
      VkBufferImageCopy packed = region;
      packed.bufferOffset = 0;
      packed.bufferRowLength = 0;
      packed.bufferImageHeight = 0;
      vkCmdCopyImageToBuffer(command, image, VK_IMAGE_LAYOUT_GENERAL,
                             capture.buffer, 1, &packed);
      for (unsigned z = 0; z < slices; ++z)
        for (unsigned y = 0; y < rows; ++y)
          for (unsigned x = 0; x < row_blocks * shape->bytes; ++x) {
            unsigned offset = start + z * slice_size + y * stride + x;
            uint8_t value = read_virtual(expected[0], maps[0], offset);
            write_virtual(expected[1], maps[1], offset, value);
            expected_capture[(z * rows + y) * row_blocks * shape->bytes + x] =
                value;
          }
      result = sparse[1];
    }
    barrier(command);
    if (test != 7) {
      copy(command, result, readback.buffer, 0, 0, result_size, test % 2);
      unsigned b = result == sparse[0] ? 0 : 1;
      for (unsigned i = 0; i < result_size; ++i)
        expected_read[i] = read_virtual(expected[b], maps[b], i);
    }
    barrier(command);
    vkCmdDispatch(command, 4, 1, 1);
    barrier(command);
    CHECK(vkEndCommandBuffer(command));
    VkSparseMemoryBind binds[2][3];
    VkSparseBufferMemoryBindInfo buffer_binds[2];
    for (unsigned b = 0; b < 2; ++b) {
      for (unsigned i = 0; i < 3; ++i)
        binds[b][i] = (VkSparseMemoryBind){
            .resourceOffset = i * PAGE,
            .size = PAGE,
            .memory = maps[b][i] >= 0 ? backing[b].memory : VK_NULL_HANDLE,
            .memoryOffset = maps[b][i] >= 0 ? (unsigned)maps[b][i] * PAGE : 0};
      buffer_binds[b] = (VkSparseBufferMemoryBindInfo){
          .buffer = sparse[b], .bindCount = 3, .pBinds = binds[b]};
    }
    uint64_t value = test + 1;
    VkTimelineSemaphoreSubmitInfo bind_timeline = {
        .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .signalSemaphoreValueCount = 1,
        .pSignalSemaphoreValues = &value};
    VkBindSparseInfo bind_info = {.sType = VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,
                                  .pNext = &bind_timeline,
                                  .bufferBindCount = 2,
                                  .pBufferBinds = buffer_binds,
                                  .signalSemaphoreCount = 1,
                                  .pSignalSemaphores = &mapped};
    CHECK(vkQueueBindSparse(binding_queue, 1, &bind_info, VK_NULL_HANDLE));
    VkTimelineSemaphoreSubmitInfo submit_timeline = {
        .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .waitSemaphoreValueCount = 1,
        .pWaitSemaphoreValues = &value};
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                           .pNext = &submit_timeline,
                           .waitSemaphoreCount = 1,
                           .pWaitSemaphores = &mapped,
                           .pWaitDstStageMask = &stage,
                           .commandBufferCount = 1,
                           .pCommandBuffers = &command};
    CHECK(vkResetFences(device, 1, &fence));
    CHECK(vkQueueSubmit(queue, 1, &submit, fence));
    CHECK(vkWaitForFences(device, 1, &fence, VK_TRUE, 30000000000ull));
    CHECK(vkQueueWaitIdle(queue));
    CHECK(vkQueueWaitIdle(binding_queue));
    unsigned bad =
        compare((uint8_t *)readback.data, expected_read, SIZE, "readback");
    bad += compare((uint8_t *)capture.data, expected_capture, SIZE,
                   "image capture");
    for (unsigned b = 0; b < 2; ++b)
      bad += compare((uint8_t *)backing[b].data, expected[b], SIZE,
                     "physical backing");
    for (unsigned i = 0; i < 256; ++i)
      if (restored.data[i] != (push[0] ^ i))
        ++bad;
    printf("TRANSFER case=%u name=%s checked=%u mismatches=%u %s\n", test,
           test >= 10 ? images[test - 10].name : "buffer", SIZE * 4 + 256, bad,
           bad ? "FAIL" : "PASS");
    failures += bad != 0;
    if (image) {
      vkDestroyImage(device, image, NULL);
      vkFreeMemory(device, image_memory, NULL);
    }
  }
  free(expected[0]);
  free(expected[1]);
  free(expected_read);
  free(expected_capture);
  vkDestroyCommandPool(device, command_pool, NULL);
  vkDestroyDescriptorPool(device, pool, NULL);
  vkDestroyPipeline(device, pipeline, NULL);
  vkDestroyPipelineLayout(device, layout, NULL);
  vkDestroyDescriptorSetLayout(device, set_layout, NULL);
  vkDestroyFence(device, fence, NULL);
  vkDestroySemaphore(device, mapped, NULL);
  for (unsigned b = 0; b < 2; ++b) {
    vkDestroyBuffer(device, sparse[b], NULL);
    free_buffer(device, backing[b]);
  }
  free_buffer(device, source);
  free_buffer(device, readback);
  free_buffer(device, capture);
  free_buffer(device, restored);
  vkDestroyDevice(device, NULL);
  vkDestroyInstance(instance, NULL);
  return failures ? 1 : 0;
}
