#version 450
layout(push_constant) uniform Frame { uint phase; } frame;
layout(location=0) out vec4 color;
void main() {
    uvec2 cell = uvec2(gl_FragCoord.xy) / 8u;
    uint channel = (cell.x + 2u * cell.y + frame.phase) % 3u;
    color = vec4(0.0, 0.0, 0.0, 1.0);
    color[channel] = 1.0;
}
