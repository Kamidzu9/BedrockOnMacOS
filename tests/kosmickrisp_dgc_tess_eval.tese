#version 450
#extension GL_EXT_buffer_reference : require
layout(buffer_reference, std430, buffer_reference_align=16) readonly buffer CBV { vec4 color; vec4 transform; };
layout(push_constant, std430) uniform Push { CBV root; } constants;
layout(triangles,equal_spacing,ccw) in;
layout(location=0) in vec4 input_color[];
layout(location=0) out vec4 output_color;
void main() {
    gl_Position=gl_TessCoord.x*gl_in[0].gl_Position
               +gl_TessCoord.y*gl_in[1].gl_Position
               +gl_TessCoord.z*gl_in[2].gl_Position;
    output_color=gl_TessCoord.x*input_color[0]
                +gl_TessCoord.y*input_color[1]
                +gl_TessCoord.z*input_color[2];
    if (any(greaterThan(abs(output_color-constants.root.color),vec4(0.001))))
        output_color=vec4(1,0,1,1);
}
