// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <vulkan/vulkan.h>

struct Grid {
    VkDevice dev{};
    VkImageView view{};
    VkRenderPass pass{};
    VkFramebuffer fb{};
    VkPipelineLayout layout{};
    VkPipeline pipeline{};
    VkShaderModule vert{}, frag{};

    void release() {
        if (pipeline) vkDestroyPipeline(dev,pipeline,nullptr);
        if (layout) vkDestroyPipelineLayout(dev,layout,nullptr);
        if (vert) vkDestroyShaderModule(dev,vert,nullptr);
        if (frag) vkDestroyShaderModule(dev,frag,nullptr);
        if (fb) vkDestroyFramebuffer(dev,fb,nullptr);
        if (pass) vkDestroyRenderPass(dev,pass,nullptr);
        if (view) vkDestroyImageView(dev,view,nullptr);
    }
    int init(VkDevice device,VkImage image) {
        dev=device;
        VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        vi.image=image; vi.format=VK_FORMAT_R8G8B8A8_UNORM; vi.viewType=VK_IMAGE_VIEW_TYPE_2D;
        vi.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
        if (vkCreateImageView(dev,&vi,nullptr,&view)!=VK_SUCCESS) return 18;
        VkAttachmentDescription desc{};
        desc.format=vi.format; desc.samples=VK_SAMPLE_COUNT_1_BIT;
        desc.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR; desc.storeOp=VK_ATTACHMENT_STORE_OP_STORE;
        desc.stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE;
        desc.stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE;
        desc.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED;
        desc.finalLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        VkAttachmentReference ref{0,desc.finalLayout};
        VkSubpassDescription sub{};
        sub.pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS;
        sub.colorAttachmentCount=1; sub.pColorAttachments=&ref;
        VkRenderPassCreateInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
        rp.attachmentCount=1; rp.pAttachments=&desc; rp.subpassCount=1; rp.pSubpasses=&sub;
        if (vkCreateRenderPass(dev,&rp,nullptr,&pass)!=VK_SUCCESS) return 19;
        VkFramebufferCreateInfo fi{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
        fi.renderPass=pass; fi.attachmentCount=1; fi.pAttachments=&view;
        fi.width=fi.height=64; fi.layers=1;
        if (vkCreateFramebuffer(dev,&fi,nullptr,&fb)!=VK_SUCCESS) return 20;
        static const uint32_t vs[] =
#include "grid_vert.h"
        ;
        static const uint32_t fs[] =
#include "grid_frag.h"
        ;
        VkShaderModuleCreateInfo sm{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        sm.codeSize=sizeof(vs); sm.pCode=vs;
        if (vkCreateShaderModule(dev,&sm,nullptr,&vert)!=VK_SUCCESS) return 21;
        sm.codeSize=sizeof(fs); sm.pCode=fs;
        if (vkCreateShaderModule(dev,&sm,nullptr,&frag)!=VK_SUCCESS) return 22;
        VkPipelineShaderStageCreateInfo stages[2]{};
        for (auto &s:stages) {
            s.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
            s.pName="main";
        }
        stages[0].stage=VK_SHADER_STAGE_VERTEX_BIT; stages[0].module=vert;
        stages[1].stage=VK_SHADER_STAGE_FRAGMENT_BIT; stages[1].module=frag;
        VkPushConstantRange range{VK_SHADER_STAGE_FRAGMENT_BIT,0,4};
        VkPipelineLayoutCreateInfo li{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        li.pushConstantRangeCount=1; li.pPushConstantRanges=&range;
        if (vkCreatePipelineLayout(dev,&li,nullptr,&layout)!=VK_SUCCESS) return 23;
        VkPipelineVertexInputStateCreateInfo input{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
        VkPipelineInputAssemblyStateCreateInfo assembly{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
        assembly.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        VkViewport vp{0,0,64,64,0,1};
        VkRect2D rect{{0,0},{64,64}};
        VkPipelineViewportStateCreateInfo viewport{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
        viewport.viewportCount=viewport.scissorCount=1; viewport.pViewports=&vp; viewport.pScissors=&rect;
        VkPipelineRasterizationStateCreateInfo raster{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
        raster.lineWidth=1; raster.polygonMode=VK_POLYGON_MODE_FILL;
        VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
        ms.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
        VkPipelineColorBlendAttachmentState attachment{};
        attachment.colorWriteMask=0xf;
        VkPipelineColorBlendStateCreateInfo blend{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
        blend.attachmentCount=1; blend.pAttachments=&attachment;
        VkGraphicsPipelineCreateInfo pi{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
        pi.stageCount=2; pi.pStages=stages; pi.pVertexInputState=&input;
        pi.pInputAssemblyState=&assembly; pi.pViewportState=&viewport;
        pi.pRasterizationState=&raster; pi.pMultisampleState=&ms;
        pi.pColorBlendState=&blend; pi.layout=layout; pi.renderPass=pass;
        return vkCreateGraphicsPipelines(dev,VK_NULL_HANDLE,1,&pi,nullptr,&pipeline)==VK_SUCCESS?0:24;
    }
    void draw(VkCommandBuffer cmd,uint32_t phase) {
        VkClearValue clear{};
        VkRenderPassBeginInfo begin{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
        begin.renderPass=pass; begin.framebuffer=fb; begin.renderArea.extent={64,64};
        begin.clearValueCount=1; begin.pClearValues=&clear;
        vkCmdBeginRenderPass(cmd,&begin,VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipeline);
        vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_FRAGMENT_BIT,0,sizeof(phase),&phase);
        vkCmdDraw(cmd,3,1,0,0);
        vkCmdEndRenderPass(cmd);
    }
};
