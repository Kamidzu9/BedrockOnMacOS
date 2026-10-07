#version 450
layout(location = 0) in vec4 color;
layout(location = 0) out vec4 output_color;
void main() {
#ifdef ALTERNATIVE_PIPELINE
    output_color = vec4(color.g, color.b, color.r, color.a);
#else
    output_color = color;
#endif
}
