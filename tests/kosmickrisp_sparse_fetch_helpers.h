#ifndef KOSMICKRISP_SPARSE_FETCH_HELPERS_H
#define KOSMICKRISP_SPARSE_FETCH_HELPERS_H
struct sparse_fetch_input { VkBuffer buffer; VkDeviceSize offset; };
static inline struct sparse_fetch_input fetch_input(VkDevice device, VkBufferUsageFlags usage, unsigned offset) {
    struct sparse_fetch_input input={.offset=offset};
    VkBufferCreateInfo info={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .flags=VK_BUFFER_CREATE_SPARSE_BINDING_BIT|VK_BUFFER_CREATE_SPARSE_RESIDENCY_BIT|VK_BUFFER_CREATE_SPARSE_ALIASED_BIT,
        .size=3*65536,.usage=usage};
    CHECK(vkCreateBuffer(device,&info,NULL,&input.buffer));
    return input;
}
static inline void fetch_binding(VkSparseMemoryBind binds[3], struct allocation backing, unsigned number) {
    for (unsigned p=0;p<3;p++) binds[p]=(VkSparseMemoryBind){.resourceOffset=p*65536,.size=65536,
        .memory=p<2?backing.memory:VK_NULL_HANDLE,.memoryOffset=p<2?((p+number)%3)*65536:0};
}
static inline void fetch_write(struct allocation backing, unsigned number, unsigned offset, const void *data, unsigned size) {
    for (unsigned b=0;b<size;b++) ((uint8_t *)backing.data)[((offset+b)/65536+number)%3*65536+(offset+b)%65536]=((const uint8_t *)data)[b];
}


#endif
