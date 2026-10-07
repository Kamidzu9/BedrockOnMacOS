#version 450
#extension GL_EXT_buffer_reference : require
layout(buffer_reference, std430, buffer_reference_align=16) readonly buffer CBV { vec4 color; vec4 transform; };
layout(push_constant, std430) uniform Push { CBV root; } constants;
layout(vertices=3) out;
layout(location=0) in vec4 input_color[];
layout(location=0) out vec4 output_color[];
void main() {
    gl_out[gl_InvocationID].gl_Position=gl_in[gl_InvocationID].gl_Position;
    output_color[gl_InvocationID]=input_color[gl_InvocationID];
    if (any(notEqual(input_color[gl_InvocationID],constants.root.color)))
        output_color[gl_InvocationID]=vec4(1,0,1,1);
    if (gl_InvocationID==0) {
        gl_TessLevelOuter[0]=1;
        gl_TessLevelOuter[1]=1;
        gl_TessLevelOuter[2]=1;
        gl_TessLevelInner[0]=1;
    }
}
