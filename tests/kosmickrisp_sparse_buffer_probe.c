#define main texel_unused_main
#include "kosmickrisp_texel_probe.c"
#undef main
#include "../artifacts/graphics-investigation/mesa-kosmickrisp-source/src/kosmickrisp/vulkan/kk_sparse.h"

#define PAGE_WORDS 16384
#define TOTAL_WORDS (3 * PAGE_WORDS)
static uint64_t address(VkDevice device, VkBuffer buffer) {
  VkBufferDeviceAddressInfo info = {
      .sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, .buffer = buffer};
  return vkGetBufferDeviceAddress(device, &info);
}
static uint32_t initial(unsigned i) { return 0x10000000u + i * 13u; }
static unsigned bad_value(uint32_t actual, uint32_t expected, unsigned index,
                          unsigned bad) {
  if (actual != expected) {
    if (!bad)
      fprintf(stderr, "FIRST index=%u actual=%08x expected=%08x\n", index,
              actual, expected);
    return bad + 1;
  }
  return bad;
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  setvbuf(stdout, NULL, _IONBF, 0);
  VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                           .apiVersion = VK_API_VERSION_1_3};
  VkInstanceCreateInfo instance_info = {
      .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
      .pApplicationInfo = &app};
  VkInstance instance;
  CHECK(vkCreateInstance(&instance_info, NULL, &instance));
  VkPhysicalDevice gpu;
  uint32_t count = 1;
  CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
  VkPhysicalDeviceFeatures features;
  vkGetPhysicalDeviceFeatures(gpu, &features);
  if (strcmp(argv[1], "--cache-info") == 0) {
    VkPhysicalDeviceVulkan12Properties properties12 = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_PROPERTIES};
    VkPhysicalDeviceProperties2 properties2 = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2,
        .pNext = &properties12};
    vkGetPhysicalDeviceProperties2(gpu, &properties2);
    VkPhysicalDeviceProperties properties = properties2.properties;
    printf("{\"pipeline_cache_uuid\":\"");
    for (unsigned i = 0; i < VK_UUID_SIZE; ++i)
      printf("%02x", properties.pipelineCacheUUID[i]);
    printf("\",\"sparse_binding\":%s,\"sparse_buffer\":%s,\"sparse_image2d\":%"
           "s,\"sparse_aliasing\":%s,\"residency_feedback\":%s,\"shader_min_"
           "lod\":%s,\"filter_minmax\":%s}\n",
           features.sparseBinding ? "true" : "false",
           features.sparseResidencyBuffer ? "true" : "false",
           features.sparseResidencyImage2D ? "true" : "false",
           features.sparseResidencyAliased ? "true" : "false",
           features.shaderResourceResidency ? "true" : "false",
           features.shaderResourceMinLod ? "true" : "false",
           properties12.filterMinmaxSingleComponentFormats ? "true" : "false");
    vkDestroyInstance(instance, NULL);
    return 0;
  }
  VkPhysicalDeviceMemoryProperties props;
  vkGetPhysicalDeviceMemoryProperties(gpu, &props);
  uint32_t families = 0;
  vkGetPhysicalDeviceQueueFamilyProperties(gpu, &families, NULL);
  VkQueueFamilyProperties *queues = calloc(families, sizeof(*queues));
  vkGetPhysicalDeviceQueueFamilyProperties(gpu, &families, queues);
  uint32_t family = 0;
  while (family < families &&
         !(queues[family].queueFlags & VK_QUEUE_COMPUTE_BIT))
    ++family;
  free(queues);
  if (family == families)
    return 3;
  float priority = 1;
  VkDeviceQueueCreateInfo queue_info = {
      .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
      .queueFamilyIndex = family,
      .queueCount = 1,
      .pQueuePriorities = &priority};
  VkPhysicalDeviceVulkan12Features features12 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
      .bufferDeviceAddress = VK_TRUE};
  VkPhysicalDeviceFeatures enabled = {.shaderInt64 = VK_TRUE};
  VkDeviceCreateInfo device_info = {.sType =
                                        VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                                    .pNext = &features12,
                                    .pEnabledFeatures = &enabled,
                                    .queueCreateInfoCount = 1,
                                    .pQueueCreateInfos = &queue_info};
  VkDevice device;
  CHECK(vkCreateDevice(gpu, &device_info, NULL, &device));
  VkQueue queue;
  vkGetDeviceQueue(device, family, 0, &queue);
  VkBufferUsageFlags usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                             VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
  struct allocation data =
                        make_buffer_size(gpu, device, usage, TOTAL_WORDS * 4),
                    tables[2],
                    out = make_buffer_size(gpu, device,
                                           VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                                           TOTAL_WORDS * 16);
  uint64_t data_address = address(device, data.buffer), virtual_address[2];
  struct kk_sparse_buffer_table *table[2];
  for (unsigned t = 0; t < 2; ++t) {
    tables[t] = make_buffer_size(gpu, device, usage, 1024);
    uint64_t gpu_address = address(device, tables[t].buffer);
    unsigned offset = (-gpu_address) & 255;
    table[t] = (void *)((uint8_t *)tables[t].data + offset);
    if (!kk_sparse_buffer_address(gpu_address + offset, TOTAL_WORDS * 4,
                                  &virtual_address[t])) {
      fprintf(stderr, "TABLE address=%llx unsupported\n",
              (unsigned long long)(gpu_address + offset));
      return 4;
    }
  }
  printf("ADDRESS native=%llx virtual=%llx page_size=65536\n",
         (unsigned long long)data_address,
         (unsigned long long)virtual_address[0]);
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
                                    .size = 32};
  VkPipelineLayoutCreateInfo layout_info = {
      .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
      .setLayoutCount = 1,
      .pSetLayouts = &set_layout,
      .pushConstantRangeCount = 1,
      .pPushConstantRanges = &push_range};
  VkPipelineLayout layout;
  CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
  VkPipeline pipeline = make_pipeline(device, layout, argv[1], "sparse-buffer");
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
  VkDescriptorBufferInfo buffer_info = {.buffer = out.buffer,
                                        .range = VK_WHOLE_SIZE};
  VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                                .dstSet = set,
                                .descriptorCount = 1,
                                .descriptorType =
                                    VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                                .pBufferInfo = &buffer_info};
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
  unsigned failures = 0;
  bool dense_only = getenv("KK_PAGING_DENSE_CONTROL") != NULL;
  for (unsigned test = dense_only ? 12 : 0; test < (dense_only ? 13 : 12);
       ++test) {
    for (unsigned i = 0; i < TOTAL_WORDS; ++i)
      data.data[i] = initial(i);
    memset(out.data, 0, TOTAL_WORDS * 16);
    for (unsigned t = 0; t < 2; ++t) {
      table[t]->size_B = TOTAL_WORDS * 4;
      table[t]->reserved = 0;
      for (unsigned page = 0; page < 3; ++page)
        table[t]->pages[page] = data_address + page * 65536;
    }
    unsigned op = 0, n = TOTAL_WORDS;
    if (test == 0)
      table[0]->pages[1] = 0;
    if (test == 1) {
      table[0]->pages[0] = data_address + 131072;
      table[0]->pages[2] = data_address;
    }
    if (test == 2 || test == 4) {
      table[0]->pages[1] = data_address;
      n = PAGE_WORDS;
      op = test == 2 ? 1 : 3;
    }
    if (test == 3) {
      table[0]->pages[0] = 0;
      n = PAGE_WORDS;
      op = 2;
    }
    if (test == 5 || test == 6) {
      n = 1;
      op = 4;
      if (test == 6)
        table[0]->pages[1] = 0;
    }
    if (test == 7) {
      n = 1;
      op = 5;
      table[0]->size_B = 131086;
    }
    if (test == 8) {
      n = PAGE_WORDS;
      op = 6;
      table[1]->pages[0] = data_address + 131072;
      memcpy(data.data, &virtual_address[1], 8);
    }
    if (test == 10) {
      table[0]->pages[0] = table[0]->pages[1] = 0;
      n = PAGE_WORDS;
      op = 3;
    }
    if (test == 11) {
      table[0]->size_B = 0;
      table[0]->pages[0] = UINT64_MAX;
    }
    if (test == 9) {
      table[0]->size_B = 65536;
      table[0]->pages[1] = UINT64_MAX;
      table[0]->pages[2] = UINT64_MAX;
    }
    struct {
      uint64_t a, b, dense;
      uint32_t mode, count;
    } push = {dense_only ? data_address : virtual_address[0],
              dense_only ? data_address : virtual_address[1], data_address, op,
              n};
    CHECK(vkResetCommandBuffer(command, 0));
    VkCommandBufferBeginInfo begin = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    CHECK(vkBeginCommandBuffer(command, &begin));
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0,
                            1, &set, 0, NULL);
    vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                       sizeof(push), &push);
    vkCmdDispatch(command, (n + 63) / 64, 1, 1);
    VkMemoryBarrier barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                               .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT,
                               .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                         VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier, 0, NULL, 0,
                         NULL);
    CHECK(vkEndCommandBuffer(command));
    VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                           .commandBufferCount = 1,
                           .pCommandBuffers = &command};
    CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
    CHECK(vkQueueWaitIdle(queue));
    unsigned bad = 0, checks = 0;
    for (unsigned i = 0; i < n; ++i) {
      uint32_t expected[4] = {0};
      if (op == 0) {
        unsigned page = i / PAGE_WORDS;
        uint64_t base = table[0]->pages[page];
        expected[0] = (i * 4 >= table[0]->size_B || !base)
                          ? 0
                          : initial((base - data_address) / 4 + i % PAGE_WORDS);
        expected[1] = initial(i);
        expected[2] = initial(i);
      }
      if (op == 1)
        expected[0] = expected[1] = expected[2] = 0xab000000u ^ i;
      if (op == 2) {
        expected[0] = 0;
        expected[1] = expected[2] = initial(i);
      }
      if (op == 3 && test != 10) {
        expected[0] = initial(i);
        expected[1] = initial(i) + 1;
        expected[2] = initial(i) + 3;
        expected[3] = 0xef000000u ^ i;
      }
      if (op == 4) {
        expected[0] = initial(PAGE_WORDS - 2);
        expected[1] = initial(PAGE_WORDS - 1);
        expected[2] = test == 6 ? 0 : initial(PAGE_WORDS);
        expected[3] = test == 6 ? 0 : initial(PAGE_WORDS + 1);
      }
      if (op == 5) {
        expected[0] = initial(PAGE_WORDS - 2);
        expected[1] = initial(PAGE_WORDS - 1);
        expected[2] = initial(2 * PAGE_WORDS + 2);
        expected[3] = 0;
      }
      if (op == 6) {
        expected[0] = expected[1] = initial(2 * PAGE_WORDS + i);
        expected[2] = i < 2 ? ((uint32_t *)&virtual_address[1])[i] : initial(i);
      }
      for (unsigned c = 0; c < 4; ++c) {
        bad = bad_value(out.data[4 * i + c], expected[c], 4 * i + c, bad);
        checks++;
      }
    }
    for (unsigned i = 0; i < TOTAL_WORDS; ++i) {
      uint32_t expected = initial(i);
      if ((op == 1 || (op == 3 && test != 10)) && i < PAGE_WORDS)
        expected = (op == 1 ? 0xab000000u : 0xef000000u) ^ i;
      if (op == 4 && i >= PAGE_WORDS - 2 && i < PAGE_WORDS + 2 &&
          (test != 6 || i < PAGE_WORDS))
        expected = 0x12340001u + i - (PAGE_WORDS - 2);
      if (op == 6 && i < 2)
        expected = ((uint32_t *)&virtual_address[1])[i];
      bad = bad_value(data.data[i], expected, i, bad);
      checks++;
    }
    printf("PAGING case=%u mode=%u checked=%u mismatches=%u %s\n", test, op,
           checks, bad, bad ? "FAIL" : "PASS");
    failures += bad != 0;
  }
  vkDestroyCommandPool(device, command_pool, NULL);
  vkDestroyDescriptorPool(device, pool, NULL);
  vkDestroyPipeline(device, pipeline, NULL);
  vkDestroyPipelineLayout(device, layout, NULL);
  vkDestroyDescriptorSetLayout(device, set_layout, NULL);
  free_buffer(device, out);
  for (unsigned t = 0; t < 2; ++t)
    free_buffer(device, tables[t]);
  free_buffer(device, data);
  vkDestroyDevice(device, NULL);
  vkDestroyInstance(instance, NULL);
  return failures ? 1 : 0;
}
