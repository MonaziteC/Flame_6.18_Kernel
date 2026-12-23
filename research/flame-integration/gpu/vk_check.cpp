// SPDX-License-Identifier: Apache-2.0
#include <jni.h>
#include <vulkan/vulkan.h>
#include <cstring>
#include <cstdint>

// Only test-owned memory. A completed transfer is separate from window presentation.
namespace {
struct Check {
    VkInstance instance{};
    VkDevice device{};
    VkQueue queue{};
    VkCommandPool pool{};
    VkCommandBuffer cmd{};
    VkBuffer staging{};
    VkImage image{};
    VkDeviceMemory pixels{}, backing{};
    VkFence fence{};
    VkPhysicalDevice gpu{};
    uint32_t family{};
    void* mapped{};
    bool pending=false;
    ~Check() {
        if (device) {
            if (pending) vkDeviceWaitIdle(device);
            if (mapped) vkUnmapMemory(device,pixels);
            if (fence) vkDestroyFence(device,fence,nullptr);
            if (pool) vkDestroyCommandPool(device,pool,nullptr);
            if (image) vkDestroyImage(device,image,nullptr);
            if (staging) vkDestroyBuffer(device,staging,nullptr);
            if (pixels) vkFreeMemory(device,pixels,nullptr);
            if (backing) vkFreeMemory(device,backing,nullptr);
            vkDestroyDevice(device,nullptr);
        }
        if (instance) vkDestroyInstance(instance,nullptr);
    }
    bool alloc(VkMemoryRequirements r,VkMemoryPropertyFlags need,VkDeviceMemory* out) {
        VkPhysicalDeviceMemoryProperties p{};
        vkGetPhysicalDeviceMemoryProperties(gpu,&p);
        for (uint32_t i=0;i<p.memoryTypeCount;i++) {
            if (!(r.memoryTypeBits&(1u<<i)) || (p.memoryTypes[i].propertyFlags&need)!=need) continue;
            VkMemoryAllocateInfo info{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
            info.allocationSize=r.size;
            info.memoryTypeIndex=i;
            if (vkAllocateMemory(device,&info,nullptr,out)==VK_SUCCESS) return true;
        }
        return false;
    }
    int run() {
        VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        if (vkCreateInstance(&ci,nullptr,&instance)!=VK_SUCCESS) return 1;
        uint32_t count=16;
        VkPhysicalDevice devices[16]{};
        if (vkEnumeratePhysicalDevices(instance,&count,devices)!=VK_SUCCESS) return 2;
        for (uint32_t i=0;i<count;i++) {
            VkPhysicalDeviceProperties p{};
            vkGetPhysicalDeviceProperties(devices[i],&p);
#if defined(FLAME_HOST_TRANSFER) && !defined(__ANDROID__)
            if (p.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU) {
#else
            if (p.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU &&
                std::strstr(p.deviceName,"640") &&
                (std::strstr(p.deviceName,"Adreno")||std::strstr(p.deviceName,"FD640"))) {
#endif
                gpu=devices[i];break;
            }
        }
        if (!gpu) return 3;
        count=32;
        VkQueueFamilyProperties qs[32]{};
        vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,qs);
        for (;family<count;family++)
            if (qs[family].queueCount && (qs[family].queueFlags&VK_QUEUE_GRAPHICS_BIT)) break;
        if (family==count) return 4;
        float priority=1;
        VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        qi.queueFamilyIndex=family;qi.queueCount=1;qi.pQueuePriorities=&priority;
        VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        di.queueCreateInfoCount=1;di.pQueueCreateInfos=&qi;
        if (vkCreateDevice(gpu,&di,nullptr,&device)!=VK_SUCCESS) return 5;
        vkGetDeviceQueue(device,family,0,&queue);
        VkImageCreateInfo im{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        im.imageType=VK_IMAGE_TYPE_2D;im.extent={64,64,1};
        im.format=VK_FORMAT_R8G8B8A8_UNORM;im.arrayLayers=1;im.mipLevels=1;
        im.samples=VK_SAMPLE_COUNT_1_BIT;im.tiling=VK_IMAGE_TILING_OPTIMAL;
        im.usage=VK_IMAGE_USAGE_TRANSFER_DST_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
        if (vkCreateImage(device,&im,nullptr,&image)!=VK_SUCCESS) return 6;
        VkMemoryRequirements r{};
        vkGetImageMemoryRequirements(device,image,&r);
        if (!alloc(r,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT,&backing) ||
            vkBindImageMemory(device,image,backing,0)!=VK_SUCCESS) return 7;
        VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        bi.size=64*64*4;bi.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT;
        if (vkCreateBuffer(device,&bi,nullptr,&staging)!=VK_SUCCESS) return 8;
        vkGetBufferMemoryRequirements(device,staging,&r);
        if (!alloc(r,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,&pixels) ||
            vkBindBufferMemory(device,staging,pixels,0)!=VK_SUCCESS ||
            vkMapMemory(device,pixels,0,bi.size,0,&mapped)!=VK_SUCCESS) return 9;
        VkCommandPoolCreateInfo pi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        pi.queueFamilyIndex=family;pi.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
        if (vkCreateCommandPool(device,&pi,nullptr,&pool)!=VK_SUCCESS) return 10;
        VkCommandBufferAllocateInfo ai{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        ai.commandPool=pool;ai.commandBufferCount=1;ai.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        if (vkAllocateCommandBuffers(device,&ai,&cmd)!=VK_SUCCESS) return 11;
        VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        if (vkCreateFence(device,&fi,nullptr,&fence)!=VK_SUCCESS) return 12;
        for (unsigned frame=0;frame<12;frame++) {
            int status=submit(frame%3);
            if (status) return status;
        }
        return 0;
    }
    int submit(unsigned c) {
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        if (vkResetFences(device,1,&fence)!=VK_SUCCESS || vkBeginCommandBuffer(cmd,&begin)!=VK_SUCCESS) return 13;
        VkImageMemoryBarrier ib{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        ib.srcQueueFamilyIndex=ib.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;
        ib.image=image;ib.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
        ib.oldLayout=VK_IMAGE_LAYOUT_UNDEFINED;ib.newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        ib.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,nullptr,0,nullptr,1,&ib);
        VkClearColorValue color{};color.float32[c]=1; color.float32[3]=1;
        vkCmdClearColorImage(cmd,image,ib.newLayout,&color,1,&ib.subresourceRange);
        ib.oldLayout=ib.newLayout;ib.newLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        ib.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;ib.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,nullptr,0,nullptr,1,&ib);
        VkBufferImageCopy copy{};copy.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};copy.imageExtent={64,64,1};
        vkCmdCopyImageToBuffer(cmd,image,ib.newLayout,staging,1,&copy);
        VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        host.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;host.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
        if (vkEndCommandBuffer(cmd)!=VK_SUCCESS) return 14;
        VkSubmitInfo info{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        info.commandBufferCount=1;info.pCommandBuffers=&cmd;
        if (vkQueueSubmit(queue,1,&info,fence)!=VK_SUCCESS) return 15;
        pending=true;
        if (vkWaitForFences(device,1,&fence,VK_TRUE,3000000000ULL)!=VK_SUCCESS) return 16;
        pending=false;
        auto data=static_cast<const uint8_t*>(mapped);
        for(unsigned i=0;i<64*64*4;i++)
            if (data[i]!=(i%4==c || i%4==3 ? 255 : 0)) return 17;
        return 0;
    }
};
}
extern "C" JNIEXPORT jint JNICALL Java_org_flame_gpu_GpuCheck_runVulkan(JNIEnv*,jclass) {
    Check test;
    return test.run();
}
