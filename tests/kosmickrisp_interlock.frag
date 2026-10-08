#version 450
#extension GL_ARB_fragment_shader_interlock : require
#ifdef INTERLOCK_SAMPLE
layout(sample_interlock_ordered) in;
#else
layout(pixel_interlock_ordered) in;
#endif
layout(location=0) flat in uint primitive;
layout(location=0) out vec4 color;
layout(binding=3,std430) coherent buffer Values {uint value[];} values;
#ifdef INTERLOCK_SAMPLE
layout(binding=7,r32ui) coherent uniform uimage2DArray images[2];
#else
layout(binding=7,r32ui) coherent uniform uimage2D images[2];
#endif
layout(push_constant) uniform Push {uint index;} push;
void main() {
#ifdef INTERLOCK_SAMPLE
    ivec3 pixel=ivec3(gl_FragCoord.xy,gl_SampleID);
    uint address=uint(gl_SampleID)*512+uint(pixel.y)*32+uint(pixel.x);
#else
    ivec2 pixel=ivec2(gl_FragCoord.xy);
    uint address=uint(pixel.y)*32+uint(pixel.x);
#endif
    beginInvocationInterlockARB();
#ifdef ALTERNATE
    values.value[address]=values.value[address]*17+primitive+1;
    imageStore(images[push.index],pixel,uvec4(imageLoad(images[push.index],pixel).x*17+primitive+1));
#else
    values.value[address]=values.value[address]*33+primitive+1;
    imageStore(images[push.index],pixel,uvec4(imageLoad(images[push.index],pixel).x*33+primitive+1));
#endif
    endInvocationInterlockARB();
    color=vec4(0);
}
