#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(call) do { VkResult result_ = (call); if (result_ != VK_SUCCESS) { \
    fprintf(stderr, "%s failed: %d at line %d\n", #call, result_, __LINE__); exit(1); } } while (0)

struct allocation { VkBuffer buffer; VkDeviceMemory memory; uint32_t *data; };

static struct allocation make_buffer_size(VkPhysicalDevice gpu, VkDevice device, VkBufferUsageFlags usage, VkDeviceSize size) {
    struct allocation allocation = {0};
    VkBufferCreateInfo info = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = size, .usage = usage, .sharingMode = VK_SHARING_MODE_EXCLUSIVE};
    VkBufferUsageFlags2CreateInfo usage2 = {.sType=VK_STRUCTURE_TYPE_BUFFER_USAGE_FLAGS_2_CREATE_INFO, .usage=usage};
    if (usage & 0x80000000u) { info.pNext=&usage2; info.usage=0; }
    CHECK(vkCreateBuffer(device, &info, NULL, &allocation.buffer));
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(device, allocation.buffer, &requirements);
    VkPhysicalDeviceMemoryProperties properties;
    vkGetPhysicalDeviceMemoryProperties(gpu, &properties);
    uint32_t memory_type = UINT32_MAX;
    for (uint32_t i = 0; i < properties.memoryTypeCount; i++)
        if ((requirements.memoryTypeBits & (1u << i)) &&
            (properties.memoryTypes[i].propertyFlags &
             (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) ==
            (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) {
            memory_type = i; break;
        }
    if (memory_type == UINT32_MAX) { fprintf(stderr, "No coherent readback memory\n"); exit(1); }
    VkMemoryAllocateInfo memory = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = requirements.size, .memoryTypeIndex = memory_type};
    VkMemoryAllocateFlagsInfo flags = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO,
        .flags = VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT};
    if (usage & VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT) memory.pNext = &flags;
    CHECK(vkAllocateMemory(device, &memory, NULL, &allocation.memory));
    CHECK(vkBindBufferMemory(device, allocation.buffer, allocation.memory, 0));
    CHECK(vkMapMemory(device, allocation.memory, 0, VK_WHOLE_SIZE, 0, (void **)&allocation.data));
    return allocation;
}

static struct allocation make_buffer(VkPhysicalDevice gpu, VkDevice device, VkBufferUsageFlags usage) {
    return make_buffer_size(gpu, device, usage, 256);
}

static void free_buffer(VkDevice device, struct allocation allocation) {
    vkUnmapMemory(device, allocation.memory);
    vkDestroyBuffer(device, allocation.buffer, NULL);
    vkFreeMemory(device, allocation.memory, NULL);
}

static VkPipeline make_pipeline(VkDevice device, VkPipelineLayout layout, const char *directory, const char *name) {
    char path[4096];
    snprintf(path, sizeof(path), "%s/%s.spv", directory, name);
    FILE *file = fopen(path, "rb");
    if (!file) exit(1);
    fseek(file, 0, SEEK_END);
    long size = ftell(file);
    rewind(file);
    uint32_t *code = malloc((size_t)size);
    if (fread(code, 1, (size_t)size, file) != (size_t)size) exit(1);
    fclose(file);
    VkShaderModuleCreateInfo shader_info = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = (size_t)size, .pCode = code};
    VkShaderModule shader;
    CHECK(vkCreateShaderModule(device, &shader_info, NULL, &shader));
    free(code);
    VkComputePipelineCreateInfo pipeline_info = {.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .layout = layout, .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
        .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = shader, .pName = "main"}};
#ifdef DISPATCH_BASE
    pipeline_info.flags=VK_PIPELINE_CREATE_DISPATCH_BASE_BIT;
#endif
#ifdef DGC_EXECUTION_SET
    VkPipelineCreateFlags2CreateInfoKHR indirect_flags = {
        .sType=VK_STRUCTURE_TYPE_PIPELINE_CREATE_FLAGS_2_CREATE_INFO_KHR,
        .flags=VK_PIPELINE_CREATE_2_INDIRECT_BINDABLE_BIT_EXT | pipeline_info.flags};
    pipeline_info.pNext=&indirect_flags;
#endif
    VkPipeline pipeline;
    CHECK(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pipeline_info, NULL, &pipeline));
    vkDestroyShaderModule(device, shader, NULL);
    return pipeline;
}

static void put_texel(struct allocation allocation, unsigned index, unsigned bytes, unsigned component_bytes, uint32_t value) {
    for (unsigned c = 0; c < bytes; c += component_bytes)
        memcpy((uint8_t *)allocation.data + index * bytes + c, &value, component_bytes);
}

static uint32_t get_texel(struct allocation allocation, unsigned index, unsigned bytes, unsigned component_bytes) {
    uint32_t value = 0;
    memcpy(&value, (uint8_t *)allocation.data + index * bytes, component_bytes);
    return value;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc != 2) { fprintf(stderr, "Usage: %s shader-directory\n", argv[0]); return 1; }
    const char *instance_extension = VK_KHR_PORTABILITY_ENUMERATION_EXTENSION_NAME;
    VkApplicationInfo application = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "KosmicKrisp texel readback", .apiVersion = VK_API_VERSION_1_3};
    VkInstanceCreateInfo instance_info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .flags = VK_INSTANCE_CREATE_ENUMERATE_PORTABILITY_BIT_KHR, .pApplicationInfo = &application,
        .enabledExtensionCount = 1, .ppEnabledExtensionNames = &instance_extension};
    VkInstance instance;
    CHECK(vkCreateInstance(&instance_info, NULL, &instance));
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
    VkPhysicalDeviceProperties properties;
    vkGetPhysicalDeviceProperties(gpu, &properties);
    if (strcmp(argv[1], "--cache-info") == 0) {
        uint32_t extension_count = 0;
        CHECK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &extension_count, NULL));
        VkExtensionProperties *extensions = calloc(extension_count, sizeof(*extensions));
        if (!extensions) return 1;
        CHECK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &extension_count, extensions));
        int dgc = 0;
        for (uint32_t i = 0; i < extension_count; i++)
            dgc |= strcmp(extensions[i].extensionName, VK_EXT_DEVICE_GENERATED_COMMANDS_EXTENSION_NAME) == 0;
        free(extensions);
        printf("{\"pipeline_cache_uuid\":\"");
        for (unsigned i = 0; i < VK_UUID_SIZE; i++) printf("%02x", properties.pipelineCacheUUID[i]);
        printf("\",\"dgc\":%s}\n", dgc ? "true" : "false");
        vkDestroyInstance(instance, NULL);
        return 0;
    }
    printf("GPU %s\n", properties.deviceName);
    uint32_t family_count = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &family_count, NULL);
    VkQueueFamilyProperties *families = calloc(family_count, sizeof(*families));
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &family_count, families);
    uint32_t family = UINT32_MAX;
    for (uint32_t i = 0; i < family_count; i++)
        if (families[i].queueFlags & VK_QUEUE_COMPUTE_BIT) { family = i; break; }
    free(families);
    if (family == UINT32_MAX) return 1;
    float priority = 1;
    VkDeviceQueueCreateInfo queue_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority};
    VkPhysicalDeviceRobustness2FeaturesEXT robust = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ROBUSTNESS_2_FEATURES_EXT,
        .robustBufferAccess2 = VK_TRUE, .robustImageAccess2 = VK_TRUE};
    const char *device_extension = VK_EXT_ROBUSTNESS_2_EXTENSION_NAME;
    VkPhysicalDeviceFeatures features = {.robustBufferAccess = VK_TRUE, .shaderStorageImageExtendedFormats = VK_TRUE};
    VkDeviceCreateInfo device_info = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &robust,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info,
        .enabledExtensionCount = 1, .ppEnabledExtensionNames = &device_extension, .pEnabledFeatures = &features};
    VkDevice device;
    CHECK(vkCreateDevice(gpu, &device_info, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, family, 0, &queue);
    VkDescriptorSetLayoutBinding bindings[] = {
        {.binding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_TEXEL_BUFFER, .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
        {.binding = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_TEXEL_BUFFER, .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT},
        {.binding = 2, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT}};
    VkDescriptorSetLayoutCreateInfo set_layout_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 3, .pBindings = bindings};
    VkDescriptorSetLayout set_layout;
    CHECK(vkCreateDescriptorSetLayout(device, &set_layout_info, NULL, &set_layout));
    VkPipelineLayoutCreateInfo layout_info = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = &set_layout};
    VkPipelineLayout layout;
    CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
    VkDescriptorPoolSize pool_sizes[] = {{VK_DESCRIPTOR_TYPE_UNIFORM_TEXEL_BUFFER, 1},
        {VK_DESCRIPTOR_TYPE_STORAGE_TEXEL_BUFFER, 1}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1}};
    VkDescriptorPoolCreateInfo pool_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 1, .poolSizeCount = 3, .pPoolSizes = pool_sizes};
    VkDescriptorPool pool;
    CHECK(vkCreateDescriptorPool(device, &pool_info, NULL, &pool));
    VkDescriptorSetAllocateInfo set_info = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = pool, .descriptorSetCount = 1, .pSetLayouts = &set_layout};
    VkDescriptorSet set;
    CHECK(vkAllocateDescriptorSets(device, &set_info, &set));
    VkCommandPoolCreateInfo command_pool_info = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, .queueFamilyIndex = family};
    VkCommandPool command_pool;
    CHECK(vkCreateCommandPool(device, &command_pool_info, NULL, &command_pool));
    VkCommandBufferAllocateInfo command_info = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = command_pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer command;
    CHECK(vkAllocateCommandBuffers(device, &command_info, &command));
    struct allocation input = make_buffer(gpu, device, VK_BUFFER_USAGE_UNIFORM_TEXEL_BUFFER_BIT);
    struct allocation output = make_buffer(gpu, device, VK_BUFFER_USAGE_STORAGE_TEXEL_BUFFER_BIT);
    struct allocation result = make_buffer(gpu, device, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    int failures = 0;
    const struct { const char *name; VkFormat format; unsigned bytes, component_bytes; } formats[] = {
        {"r8ui", VK_FORMAT_R8_UINT, 1, 1}, {"r16ui", VK_FORMAT_R16_UINT, 2, 2},
        {"r32ui", VK_FORMAT_R32_UINT, 4, 4}, {"rg32ui", VK_FORMAT_R32G32_UINT, 8, 4},
        {"rgba32ui", VK_FORMAT_R32G32B32A32_UINT, 16, 4}};
    for (unsigned f = 0; f < sizeof(formats) / sizeof(formats[0]); f++) {
      VkPipeline pipeline = make_pipeline(device, layout, argv[1], formats[f].name);
      unsigned bytes = formats[f].bytes, component_bytes = formats[f].component_bytes;
      for (unsigned offset = bytes; offset <= 16; offset += bytes) {
        for (unsigned i = 0; i < 256 / bytes; i++) {
            put_texel(input, i, bytes, component_bytes, 10 * (i + 1));
            put_texel(output, i, bytes, component_bytes, 11);
        }
        for (unsigned i = 0; i < 64; i++) result.data[i] = 0xdeadbeef;
        unsigned base = offset / bytes;
        put_texel(output, base, bytes, component_bytes, 22);
        put_texel(output, base + 1, bytes, component_bytes, 33);
        put_texel(output, base + 2, bytes, component_bytes, 44);
        VkBufferViewCreateInfo view_info = {.sType = VK_STRUCTURE_TYPE_BUFFER_VIEW_CREATE_INFO,
            .buffer = input.buffer, .format = formats[f].format, .offset = offset, .range = 2 * bytes};
        VkBufferView views[2];
        CHECK(vkCreateBufferView(device, &view_info, NULL, &views[0]));
        view_info.buffer = output.buffer;
        CHECK(vkCreateBufferView(device, &view_info, NULL, &views[1]));
        VkDescriptorBufferInfo result_info = {.buffer = result.buffer, .offset = 0, .range = 256};
        VkWriteDescriptorSet writes[] = {
            {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = 0,
             .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_TEXEL_BUFFER, .pTexelBufferView = &views[0]},
            {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = 1,
             .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_TEXEL_BUFFER, .pTexelBufferView = &views[1]},
            {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = 2,
             .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &result_info}};
        vkUpdateDescriptorSets(device, 3, writes, 0, NULL);
        CHECK(vkResetCommandBuffer(command, 0));
        VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        CHECK(vkBeginCommandBuffer(command, &begin));
        VkMemoryBarrier host_to_gpu = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask = VK_ACCESS_HOST_WRITE_BIT, .dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT};
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_HOST_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0,
                             1, &host_to_gpu, 0, NULL, 0, NULL);
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &set, 0, NULL);
        vkCmdDispatch(command, 1, 1, 1);
        VkMemoryBarrier gpu_to_host = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0,
                             1, &gpu_to_host, 0, NULL, 0, NULL);
        CHECK(vkEndCommandBuffer(command));
        VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &command};
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        uint32_t expected[] = {2, 2, 10 * (base + 1), 10 * (base + 2), 22, 22, 27, 0, 0, 0};
        int passed = !memcmp(result.data, expected, sizeof(expected)) && get_texel(output, base - 1, bytes, component_bytes) == 11 &&
                     get_texel(output, base, bytes, component_bytes) == 27 && get_texel(output, base + 1, bytes, component_bytes) == 77 &&
                     get_texel(output, base + 2, bytes, component_bytes) == 44;
        printf("format=%s offset=%u size=%u/%u read=%u/%u update=%u/%u bounds=%u/%u/%u %s\n", formats[f].name, offset,
               result.data[0], result.data[1], result.data[2], result.data[3], result.data[5], result.data[6],
               result.data[7], result.data[8], result.data[9], passed ? "PASS" : "FAIL");
        failures += !passed;
        vkDestroyBufferView(device, views[0], NULL);
        vkDestroyBufferView(device, views[1], NULL);
      }
      vkDestroyPipeline(device, pipeline, NULL);
    }
    free_buffer(device, input); free_buffer(device, output); free_buffer(device, result);
    vkDestroyCommandPool(device, command_pool, NULL);
    vkDestroyDescriptorPool(device, pool, NULL);
    vkDestroyPipelineLayout(device, layout, NULL);
    vkDestroyDescriptorSetLayout(device, set_layout, NULL);
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    return failures ? 1 : 0;
}
