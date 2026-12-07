#pragma once
#include <algorithm>
#include <cstdlib>
#include <queue>
#include <string>
#include <utility>
#include <vector>

// [astar]
// A* on a grid of '.' (floor) and '#' (wall). Cells are y * width + x.
// Returns the cells after start up to goal; empty if there is no way.
inline std::vector<int> findPath(const std::string& grid, int width, int start, int goal) {
    const int size = static_cast<int>(grid.size());
    auto guess = [&](int c) {  // Manhattan distance: never more than the real cost
        return std::abs(c % width - goal % width) + std::abs(c / width - goal / width);
    };
    std::vector<int> cost(size, -1), from(size, -1);
    using Entry = std::pair<int, int>;  // estimated total, cell
    std::priority_queue<Entry, std::vector<Entry>, std::greater<>> open;
    cost[start] = 0;
    open.push({guess(start), start});
    while (!open.empty()) {
        const int cell = open.top().second;
        open.pop();
        if (cell == goal) break;
        const int next[] = {cell % width ? cell - 1 : -1, cell % width < width - 1 ? cell + 1 : -1,
                            cell - width, cell + width};
        for (int n : next) {
            if (n < 0 || n >= size || grid[n] == '#') continue;
            if (cost[n] >= 0 && cost[n] <= cost[cell] + 1) continue;
            cost[n] = cost[cell] + 1;
            from[n] = cell;
            open.push({cost[n] + guess(n), n});
        }
    }
    std::vector<int> path;
    if (cost[goal] < 0) return path;
    for (int c = goal; c != start; c = from[c]) path.push_back(c);
    std::reverse(path.begin(), path.end());
    return path;
}
// [/astar]
