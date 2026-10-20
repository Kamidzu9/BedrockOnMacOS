#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace raytracing;

// Synthetic opaque triangle control. This is not a Minecraft lighting shader.
kernel void traceTriangle(instance_acceleration_structure scene [[buffer(0)]],
                          texture2d<float, access::write> color [[texture(0)]],
                          uint2 pixel [[thread_position_in_grid]]) {
    if (pixel.x >= color.get_width() || pixel.y >= color.get_height()) return;
    float2 uv = (float2(pixel) + 0.5f) / float2(color.get_width(), color.get_height());
    ray r;
    r.origin = float3(uv * 2.0f - 1.0f, 1.0f);
    r.direction = float3(0, 0, -1);
    r.min_distance = 0.001f;
    r.max_distance = 2.0f;
    intersector<triangle_data, instancing> intersect;
    intersect.assume_geometry_type(geometry_type::triangle);
    intersect.force_opacity(forced_opacity::opaque);
    auto hit = intersect.intersect(r, scene);
    float3 rgb = hit.type == intersection_type::none ? float3(0.1f, 0.2f, 0.6f)
                                                    : float3(0.2f, 0.8f, 0.2f);
    color.write(float4(rgb, 1), pixel);
}
