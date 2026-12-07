#pragma once
#include <algorithm>
#include <cstdint>
#include <vector>

// [raster]
struct Canvas {
    int width, height;
    std::vector<std::uint32_t> pixels;
    std::vector<float> depth;
    Canvas(int w, int h) : width(w), height(h), pixels(w * h, 0), depth(w * h, 1.0f) {}
};

struct Point { float x, y, z; };  // screen pixels, z from 0 (near) to 1 (far)

// Twice the signed area of abc; the sign says which side of ab the point c is on.
inline float edge(Point a, Point b, Point c) {
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
}

inline void triangle(Canvas& c, Point a, Point b, Point d, std::uint32_t colour) {
    float area = edge(a, b, d);
    if (area == 0) return;
    int x0 = std::max(0, static_cast<int>(std::min({a.x, b.x, d.x})));
    int x1 = std::min(c.width - 1, static_cast<int>(std::max({a.x, b.x, d.x})));
    int y0 = std::max(0, static_cast<int>(std::min({a.y, b.y, d.y})));
    int y1 = std::min(c.height - 1, static_cast<int>(std::max({a.y, b.y, d.y})));
    for (int y = y0; y <= y1; ++y)
        for (int x = x0; x <= x1; ++x) {
            Point p{x + 0.5f, y + 0.5f, 0};  // pixel centre
            float wa = edge(b, d, p) / area, wb = edge(d, a, p) / area, wd = edge(a, b, p) / area;
            if (wa < 0 || wb < 0 || wd < 0) continue;  // outside
            float z = wa * a.z + wb * b.z + wd * d.z;
            int i = y * c.width + x;
            if (z >= c.depth[i]) continue;  // something nearer is already there
            c.depth[i] = z;
            c.pixels[i] = colour;
        }
}
// [/raster]
