#version 450
#extension GL_EXT_buffer_reference : require
layout(triangles) in;
#ifdef DGC_GEOMETRY_INSTANCED
layout(invocations=2) in;
#endif
#ifdef DGC_GEOMETRY_POINTS
layout(points, max_vertices=6) out;
#elif defined(DGC_GEOMETRY_LINES)
layout(line_strip, max_vertices=6) out;
#else
layout(triangle_strip, max_vertices=6) out;
#endif
layout(buffer_reference, std430, buffer_reference_align=16) readonly buffer CBV { vec4 color; vec4 transform; };
#ifdef DGC_GEOMETRY_STORE
layout(buffer_reference, std430, buffer_reference_align=16) buffer Counter { uint count; };
#endif
layout(push_constant, std430) uniform Push { CBV root; } constants;
layout(location=0) in vec4 input_color[];
layout(location=0) out vec4 output_color;
void main() {
#ifdef DGC_GEOMETRY_STORE
    atomicAdd(Counter(constants.root).count,1);
#endif
#ifdef DGC_GEOMETRY_EMPTY
    uint repetitions=constants.root.color.r>0.5?0:2;
#elif defined(DGC_GEOMETRY_DYNAMIC)
    uint repetitions=constants.root.color.r>0.5?1:2;
#else
    uint repetitions=1;
#endif
#ifdef DGC_GEOMETRY_POINTS
    for (uint r=0;r<repetitions;r++) {
        gl_Position=vec4(constants.root.transform.z*1.5,0,0,1);
        gl_PointSize=4;
        output_color=constants.root.color;
        EmitVertex();
        EndPrimitive();
    }
#elif defined(DGC_GEOMETRY_LINES)
    for (uint r=0;r<repetitions;r++) {
        for (uint v=0;v<2;v++) {
            gl_Position=vec4(constants.root.transform.z*1.5+(v==0?-0.125:0.125),0.0625,0,1);
            output_color=constants.root.color;
            EmitVertex();
        }
        EndPrimitive();
    }
#else
    for (uint r=0;r<repetitions;r++) {
        for (uint v=0;v<3;v++) {
            gl_Position=gl_in[v].gl_Position;
            output_color=input_color[v];
            if (any(greaterThan(abs(input_color[v]-constants.root.color),vec4(0.001))))
                output_color=vec4(1,0,1,1);
#ifdef DGC_GEOMETRY_LAYERS
            gl_Layer=constants.root.color.g>0.5?1:0;
#endif
            EmitVertex();
        }
        EndPrimitive();
    }
#endif
}
