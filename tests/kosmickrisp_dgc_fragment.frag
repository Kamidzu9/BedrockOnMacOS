#version 450
#ifdef SPARSE_STAGE_BUFFERS
#extension GL_EXT_buffer_reference : require
layout(buffer_reference, std430, buffer_reference_align=16) readonly buffer CBV { vec4 color; vec4 transform; };
layout(push_constant, std430) uniform Push { CBV root; } constants;
#endif
layout(location = 0) in vec4 color;
layout(location = 0) out vec4 output_color;
void main() {
#ifdef ALTERNATIVE_PIPELINE
    output_color = vec4(color.g, color.b, color.r, color.a);
#else
    output_color = color;
#ifdef SPARSE_STAGE_BUFFERS
    if (any(greaterThan(abs(color-constants.root.color),vec4(0.001))))
        output_color=vec4(1,0,1,1);
#endif
#endif
}
