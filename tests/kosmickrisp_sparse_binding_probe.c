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
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(gpu, &properties);
    printf("{\"pipeline_cache_uuid\":\"");
    for (unsigned i = 0; i < VK_UUID_SIZE; ++i)
      printf("%02x", properties.pipelineCacheUUID[i]);
    printf("\",\"sparse_binding\":%s,\"sparse_buffer\":%s,\"sparse_image2d\":%"
           "s,\"sparse_aliasing\":%s}\n",
           features.sparseBinding ? "true" : "false",
           features.sparseResidencyBuffer ? "true" : "false",
           features.sparseResidencyImage2D ? "true" : "false",
           features.sparseResidencyAliased ? "true" : "false");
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
  float priority[2] = {1, 1};
  VkDeviceQueueCreateInfo queue_info = {
      .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
      .queueFamilyIndex = family,
      .queueCount = 2,
      .pQueuePriorities = priority};
  VkPhysicalDeviceVulkan12Features features12 = {
      .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
      .bufferDeviceAddress = VK_TRUE,
      .timelineSemaphore = VK_TRUE};
  VkPhysicalDeviceFeatures enabled = {
      .shaderInt64 = VK_TRUE,
      .robustBufferAccess = getenv("KK_BINDING_ROBUST") &&
                            strcmp(getenv("KK_BINDING_ROBUST"), "1") == 0};
  VkDeviceCreateInfo device_info = {.sType =
                                        VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                                    .pNext = &features12,
                                    .pEnabledFeatures = &enabled,
                                    .queueCreateInfoCount = 1,
                                    .pQueueCreateInfos = &queue_info};
  if (getenv("KK_BINDING_REJECTION"))
    queue_info.queueCount = 1;
  VkDevice device;
  CHECK(vkCreateDevice(gpu, &device_info, NULL, &device));
  VkQueue queue;
  vkGetDeviceQueue(device, family, 0, &queue);
  VkQueue binding_queue;
  if (!getenv("KK_BINDING_REJECTION"))
    vkGetDeviceQueue(device, family, 1, &binding_queue);
  VkBufferUsageFlags usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                             VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
  struct allocation data =
                        make_buffer_size(gpu, device, usage, TOTAL_WORDS * 4),
                    tables[2],
                    out = make_buffer_size(gpu, device,
                                           VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                                           TOTAL_WORDS * 16);
  VkSemaphoreTypeCreateInfo timeline_info = {
      .sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO,
      .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
  VkSemaphoreCreateInfo semaphore_info = {
      .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO,
      .pNext = &timeline_info};
  VkSemaphore gate, mapped;
  CHECK(vkCreateSemaphore(device, &semaphore_info, NULL, &gate));
  CHECK(vkCreateSemaphore(device, &semaphore_info, NULL, &mapped));
  semaphore_info.pNext = NULL;
  VkSemaphore binary;
  CHECK(vkCreateSemaphore(device, &semaphore_info, NULL, &binary));
  VkFenceCreateInfo fence_info = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
  VkFence bind_fence, draw_fence;
  CHECK(vkCreateFence(device, &fence_info, NULL, &bind_fence));
  CHECK(vkCreateFence(device, &fence_info, NULL, &draw_fence));
  VkBufferCreateInfo sparse_info = {
      .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
      .flags = VK_BUFFER_CREATE_SPARSE_BINDING_BIT |
               VK_BUFFER_CREATE_SPARSE_RESIDENCY_BIT |
               VK_BUFFER_CREATE_SPARSE_ALIASED_BIT,
      .size = TOTAL_WORDS * 4,
      .usage = usage};
  bool rejection = getenv("KK_BINDING_REJECTION") != NULL;
  if (rejection) {
    VkBuffer rejected;
    VkResult result = vkCreateBuffer(device, &sparse_info, NULL, &rejected);
    if (result != VK_ERROR_FEATURE_NOT_PRESENT) {
      fprintf(stderr, "SPARSE default-off returned %d\n", result);
      return 1;
    }
    printf("BINDING default-off PASS\n");
    vkDestroyFence(device, bind_fence, NULL);
    vkDestroyFence(device, draw_fence, NULL);
    vkDestroySemaphore(device, gate, NULL);
    vkDestroySemaphore(device, mapped, NULL);
    vkDestroySemaphore(device, binary, NULL);
    free_buffer(device, out);
    free_buffer(device, data);
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    return 0;
  }
  for (unsigned bit = 0; bit < 6; ++bit) {
    const VkBufferUsageFlags unsupported[] = {
        VK_BUFFER_USAGE_UNIFORM_TEXEL_BUFFER_BIT,
        VK_BUFFER_USAGE_TRANSFORM_FEEDBACK_BUFFER_BIT_EXT,
        VK_BUFFER_USAGE_STORAGE_TEXEL_BUFFER_BIT,
        VK_BUFFER_USAGE_INDEX_BUFFER_BIT,
        VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT,
        VK_BUFFER_USAGE_TRANSFORM_FEEDBACK_COUNTER_BUFFER_BIT_EXT};
    sparse_info.usage = usage | unsupported[bit];
    VkBuffer rejected;
    if (vkCreateBuffer(device, &sparse_info, NULL, &rejected) !=
        VK_ERROR_FEATURE_NOT_PRESENT)
      return 1;
  }
  sparse_info.usage = usage | VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT;
  printf("BINDING unsupported-usage rejection PASS\n");
  uint64_t data_address = address(device, data.buffer), virtual_address[2];
  struct kk_sparse_buffer_table *table[2];
  for (unsigned t = 0; t < 2; ++t) {
    CHECK(vkCreateBuffer(device, &sparse_info, NULL, &tables[t].buffer));
    table[t] = calloc(1, 16 + 3 * 8);
    virtual_address[t] = address(device, tables[t].buffer);
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(device, tables[t].buffer, &requirements);
    if (!(virtual_address[t] & KK_SPARSE_BUFFER_TAG) ||
        requirements.alignment != 65536 || requirements.size != TOTAL_WORDS * 4)
      return 1;
  }
  printf("ADDRESS native=%llx virtual=%llx page_size=65536\n",
         (unsigned long long)data_address,
         (unsigned long long)virtual_address[0]);
  VkDescriptorSetLayoutBinding bindings[3] = {
      {.binding = 0,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 1,
       .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
      {.binding = 2,
       .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,
       .descriptorCount = 1,
       .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT}};
  VkDescriptorSetLayoutCreateInfo set_info = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
      .bindingCount = 3,
      .pBindings = bindings};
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
  VkPipeline pipeline =
      make_pipeline(device, layout, argv[1], "sparse-binding");
  VkDescriptorPoolSize pool_size[2] = {{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2},
                                       {VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1}};
  VkDescriptorPoolCreateInfo pool_info = {
      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
      .maxSets = 1,
      .poolSizeCount = 2,
      .pPoolSizes = pool_size};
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
  uint64_t previous_a = 0, previous_b = 0;
  uint64_t buffer_size = TOTAL_WORDS * 4;
  for (unsigned test = 0; test < 11 + (unsigned)enabled.robustBufferAccess;
       ++test) {
    sparse_info.size = test == 7 ? 131086 : test == 9 ? 65536 : TOTAL_WORDS * 4;
    if (buffer_size != sparse_info.size) {
      vkDestroyBuffer(device, tables[0].buffer, NULL);
      CHECK(vkCreateBuffer(device, &sparse_info, NULL, &tables[0].buffer));
      virtual_address[0] = address(device, tables[0].buffer);
      previous_a = 0;
      buffer_size = sparse_info.size;
    }
    VkDescriptorBufferInfo inputs[2] = {
        {.buffer = tables[0].buffer, .range = VK_WHOLE_SIZE},
        {.buffer = tables[0].buffer,
         .offset = test == 11 ? 64 : 0,
         .range = test == 11 ? 256 : 16}};
    VkWriteDescriptorSet input_writes[2] = {
        {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
         .dstSet = set,
         .dstBinding = 1,
         .descriptorCount = 1,
         .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
         .pBufferInfo = &inputs[0]},
        {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
         .dstSet = set,
         .dstBinding = 2,
         .descriptorCount = 1,
         .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,
         .pBufferInfo = &inputs[1]}};
    vkUpdateDescriptorSets(device, 2, input_writes, 0, NULL);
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
    if (test == 11) {
      n = 4;
      op = 7;
    }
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
    if (test == 9) {
      table[0]->size_B = 65536;
      table[0]->pages[1] = UINT64_MAX;
      table[0]->pages[2] = UINT64_MAX;
    }
    VkSparseMemoryBind binds[2][3];
    VkSparseBufferMemoryBindInfo buffer_binds[2];
    for (unsigned t = 0; t < 2; ++t) {
      unsigned pages = t == 0 && test == 9 ? 1 : 3;
      for (unsigned page = 0; page < pages; ++page)
        binds[t][page] = (VkSparseMemoryBind){
            .resourceOffset = page * 65536,
            .size = 65536,
            .memory = table[t]->pages[page] ? data.memory : VK_NULL_HANDLE,
            .memoryOffset = table[t]->pages[page]
                                ? table[t]->pages[page] - data_address
                                : 0};
      if (t == 1 && test != 8) {
        binds[t][0].size = TOTAL_WORDS * 4;
        pages = 1;
      }
      buffer_binds[t] = (VkSparseBufferMemoryBindInfo){
          .buffer = tables[t].buffer, .bindCount = pages, .pBinds = binds[t]};
    }
    CHECK(vkResetFences(device, 1, &bind_fence));
    CHECK(vkResetFences(device, 1, &draw_fence));
    uint64_t gate_value = test + 1, map_value = 2 * test + 1;
    VkTimelineSemaphoreSubmitInfo bind_timeline = {
        .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .waitSemaphoreValueCount = 1,
        .pWaitSemaphoreValues = &gate_value,
        .signalSemaphoreValueCount = 1,
        .pSignalSemaphoreValues = &map_value};
    VkBindSparseInfo bind_info = {.sType = VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,
                                  .pNext = &bind_timeline,
                                  .waitSemaphoreCount = 1,
                                  .pWaitSemaphores = &gate,
                                  .bufferBindCount = 2,
                                  .pBufferBinds = buffer_binds,
                                  .signalSemaphoreCount = 1,
                                  .pSignalSemaphores = &mapped};
    CHECK(vkQueueBindSparse(binding_queue, 1, &bind_info, bind_fence));
    if (vkGetFenceStatus(device, bind_fence) != VK_NOT_READY)
      return 1;
    uint64_t observed;
    CHECK(vkGetSemaphoreCounterValue(device, mapped, &observed));
    if (observed >= map_value)
      return 1;
    struct {
      uint64_t a, b, dense;
      uint32_t mode, count;
    } old_push = {virtual_address[0], virtual_address[1], data_address, 0, 1};
    CHECK(vkResetCommandBuffer(command, 0));
    VkCommandBufferBeginInfo old_begin = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    CHECK(vkBeginCommandBuffer(command, &old_begin));
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0,
                            1, &set, 0, NULL);
    vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                       sizeof(old_push), &old_push);
    vkCmdDispatch(command, 1, 1, 1);
    VkMemoryBarrier old_barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
                                   .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT,
                                   .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                         VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &old_barrier, 0,
                         NULL, 0, NULL);
    CHECK(vkEndCommandBuffer(command));
    VkSubmitInfo old_submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                               .commandBufferCount = 1,
                               .pCommandBuffers = &command};
    CHECK(vkQueueSubmit(queue, 1, &old_submit, draw_fence));
    CHECK(vkWaitForFences(device, 1, &draw_fence, VK_TRUE, 30000000000ull));
    uint32_t old_a = previous_a ? initial((previous_a - data_address) / 4) : 0;
    uint32_t old_b = previous_b ? initial((previous_b - data_address) / 4) : 0;
    if (test == 8 && previous_a == data_address)
      old_a = ((uint32_t *)&virtual_address[1])[0];
    if (test == 8 && previous_b == data_address)
      old_b = ((uint32_t *)&virtual_address[1])[0];
    uint32_t old_dense =
        test == 8 ? ((uint32_t *)&virtual_address[1])[0] : initial(0);
    uint32_t old_expected[4] = {old_a, old_b, old_dense, old_a};
    for (unsigned c = 0; c < 4; ++c) {
      if (out.data[c] != old_expected[c]) {
        fprintf(stderr,
                "EARLY_BIND case=%u component=%u actual=%08x expected=%08x\n",
                test, c, out.data[c], old_expected[c]);
        return 1;
      }
    }
    if (vkGetFenceStatus(device, bind_fence) != VK_NOT_READY)
      return 1;
    CHECK(vkResetFences(device, 1, &draw_fence));
    memset(out.data, 0, TOTAL_WORDS * 16);
    struct {
      uint64_t a, b, dense;
      uint32_t mode, count;
    } push = {virtual_address[0], virtual_address[1], data_address, op, n};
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
    uint64_t next_value = map_value + 1;
    uint64_t binary_value = 0;
    VkTimelineSemaphoreSubmitInfo chain_timeline = {
        .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .waitSemaphoreValueCount = 1,
        .pWaitSemaphoreValues = &map_value,
        .signalSemaphoreValueCount = 1,
        .pSignalSemaphoreValues = &binary_value};
    VkSparseBufferMemoryBindInfo partial_bind = {
        .buffer = tables[0].buffer, .bindCount = 1, .pBinds = &binds[0][0]};
    VkBindSparseInfo chain = {.sType = VK_STRUCTURE_TYPE_BIND_SPARSE_INFO,
                              .pNext = &chain_timeline,
                              .waitSemaphoreCount = 1,
                              .pWaitSemaphores = &mapped,
                              .bufferBindCount = 1,
                              .pBufferBinds = &partial_bind,
                              .signalSemaphoreCount = 1,
                              .pSignalSemaphores = &binary};
    CHECK(vkQueueBindSparse(binding_queue, 1, &chain, VK_NULL_HANDLE));
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT;
    VkTimelineSemaphoreSubmitInfo draw_timeline = {
        .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .signalSemaphoreValueCount = 1,
        .pSignalSemaphoreValues = &next_value};
    VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
                           .pNext = &draw_timeline,
                           .waitSemaphoreCount = 1,
                           .pWaitSemaphores = &binary,
                           .pWaitDstStageMask = &stage,
                           .commandBufferCount = 1,
                           .pCommandBuffers = &command,
                           .signalSemaphoreCount = 1,
                           .pSignalSemaphores = &mapped};
    CHECK(vkQueueSubmit(queue, 1, &submit, draw_fence));
    if (vkWaitForFences(device, 1, &draw_fence, VK_TRUE, 1000000) != VK_TIMEOUT)
      return 1;
    VkSemaphoreSignalInfo signal = {.sType =
                                        VK_STRUCTURE_TYPE_SEMAPHORE_SIGNAL_INFO,
                                    .semaphore = gate,
                                    .value = gate_value};
    CHECK(vkSignalSemaphore(device, &signal));
    CHECK(vkWaitForFences(device, 1, &bind_fence, VK_TRUE, 30000000000ull));
    CHECK(vkWaitForFences(device, 1, &draw_fence, VK_TRUE, 30000000000ull));
    CHECK(vkGetSemaphoreCounterValue(device, mapped, &observed));
    if (observed != next_value)
      return 1;
    CHECK(vkQueueWaitIdle(queue));
    CHECK(vkQueueWaitIdle(binding_queue));
    previous_a = table[0]->pages[0];
    previous_b = table[1]->pages[0];
    unsigned bad = 0, checks = 4;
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
        expected[3] = table[0]->pages[0]
                          ? initial((table[0]->pages[0] - data_address) / 4)
                          : 0;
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
    printf("BINDING case=%u mode=%u checked=%u mismatches=%u %s\n", test, op,
           checks, bad, bad ? "FAIL" : "PASS");
    failures += bad != 0;
  }
  vkDestroyCommandPool(device, command_pool, NULL);
  vkDestroyDescriptorPool(device, pool, NULL);
  vkDestroyPipeline(device, pipeline, NULL);
  vkDestroyPipelineLayout(device, layout, NULL);
  vkDestroyDescriptorSetLayout(device, set_layout, NULL);
  free_buffer(device, out);
  for (unsigned t = 0; t < 2; ++t) {
    vkDestroyBuffer(device, tables[t].buffer, NULL);
    free(table[t]);
  }
  vkDestroyFence(device, bind_fence, NULL);
  vkDestroyFence(device, draw_fence, NULL);
  vkDestroySemaphore(device, gate, NULL);
  vkDestroySemaphore(device, mapped, NULL);
  vkDestroySemaphore(device, binary, NULL);
  free_buffer(device, data);
  vkDestroyDevice(device, NULL);
  vkDestroyInstance(instance, NULL);
  return failures ? 1 : 0;
}
