#version 450
#extension GL_EXT_buffer_reference : require
layout(triangles) in;
layout(triangle_strip, max_vertices=6) out;
layout(buffer_reference, std430, buffer_reference_align=16) readonly buffer CBV { vec4 color; vec4 transform; };
layout(push_constant, std430) uniform Push { CBV root; } constants;
layout(location=0) in vec4 input_color[];
layout(location=0) out vec4 output_color;
void main() {
#ifdef DGC_GEOMETRY_DYNAMIC
    uint repetitions=constants.root.color.r>0.5?1:2;
#else
    uint repetitions=1;
#endif
    for (uint r=0;r<repetitions;r++) {
        for (uint v=0;v<3;v++) {
            gl_Position=gl_in[v].gl_Position;
            output_color=input_color[v];
            if (any(greaterThan(abs(input_color[v]-constants.root.color),vec4(0.001))))
                output_color=vec4(1,0,1,1);
            EmitVertex();
        }
        EndPrimitive();
    }
}
