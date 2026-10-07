#version 450
#extension GL_EXT_buffer_reference : require
#ifdef DRAW_INDEX_BINDING
#extension GL_ARB_shader_draw_parameters : require
#endif
layout(buffer_reference, std430, buffer_reference_align = 16) readonly buffer CBV { vec4 color; vec4 transform; };
layout(push_constant, std430) uniform Push { CBV root; } constants;
#ifdef DRAW_VERTEX_BUFFER
layout(location = 0) in vec2 position;
#endif
layout(location = 0) out vec4 color;
void main() {
    vec2 vertices[6] = vec2[](vec2(-1,-1),vec2(1,-1),vec2(-1,1),vec2(-1,1),vec2(1,-1),vec2(1,1));
    #ifdef DRAW_VERTEX_BUFFER
    vec2 vertex = position;
#else
#ifdef DRAW_INDEX_BINDING
    vec2 vertex = vertices[gl_VertexIndex - (gl_BaseVertexARB==2?2:0)];
#else
    vec2 vertex = vertices[gl_VertexIndex];
#endif
#endif
    gl_Position = vec4(vertex * constants.root.transform.xy + constants.root.transform.zw, 0, 1);
    color = constants.root.color;
#ifdef DRAW_INDEX_BINDING
    if (constants.root.color.b==0 && ((gl_BaseVertexARB != -2 && gl_BaseVertexARB != 2) || gl_BaseInstanceARB != 3))
        color=vec4(1,0,1,1);
#endif
}
