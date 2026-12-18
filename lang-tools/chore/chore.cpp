// chore: runs the tasks in chore.luau. This file only gives Luau what it cannot do alone: run commands, read
// file times, load the task file. The logic is in runner.luau, which is built into the program.
#include <lua.h>
#include <lualib.h>
#include <luacode.h>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <sys/wait.h>

static const char runner[] = {
#embed "runner.luau"
    , 0};

// Compiles source and pushes the function; on a mistake pushes the message and returns false.
static bool load(lua_State* L, const std::string& name, const std::string& src) {
    size_t n;
    char* bc = luau_compile(src.data(), src.size(), nullptr, &n);
    int r = luau_load(L, ("@" + name).c_str(), bc, n, 0);
    free(bc);
    return r == 0;
}

static int run(lua_State* L) {   // host.run(command) -> exit code
    const char* cmd = luaL_checkstring(L, 1);
    fflush(stdout);
    int s = system(cmd);
    lua_pushinteger(L, s == -1 ? 127 : WIFEXITED(s) ? WEXITSTATUS(s) : 128 + WTERMSIG(s));
    return 1;
}

static int mtime(lua_State* L) {   // host.mtime(path) -> seconds, or nil if there is no such file
    struct stat st;
    if (stat(luaL_checkstring(L, 1), &st)) return lua_pushnil(L), 1;
    lua_pushnumber(L, st.st_mtim.tv_sec + st.st_mtim.tv_nsec / 1e9);
    return 1;
}

static int stderr_(lua_State* L) {   // host.stderr(text)
    fputs(luaL_checkstring(L, 1), stderr);
    return 0;
}

static int loadfile(lua_State* L) {   // host.load(path) -> what the file returns; errors if it cannot
    const char* path = luaL_checkstring(L, 1);
    std::ifstream f(path);
    if (!f) luaL_error(L, "cannot open %s", path);
    std::stringstream ss;
    ss << f.rdbuf();
    lua_State* T = lua_newthread(L);
    if (!load(T, path, ss.str()) || lua_pcall(T, 0, 1, 0)) {
        lua_xmove(T, L, 1);
        lua_error(L);
    }
    lua_xmove(T, L, 1);
    return 1;
}

int main(int argc, char** argv) {
    lua_State* L = luaL_newstate();
    luaL_openlibs(L);
    luaL_sandbox(L);   // the standard library is read-only from here on
    luaL_sandboxthread(L);
    if (!load(L, "runner.luau", runner) || lua_pcall(L, 0, 1, 0)) {
        fprintf(stderr, "chore: %s\n", lua_tostring(L, -1));
        return 2;
    }
    lua_getfield(L, -1, "main");
    lua_newtable(L);   // the host table
    const luaL_Reg fns[] = {{"run", run}, {"mtime", mtime}, {"stderr", stderr_}, {"load", loadfile}, {nullptr, nullptr}};
    luaL_register(L, nullptr, fns);
    lua_createtable(L, argc - 1, 0);
    for (int i = 1; i < argc; i++) lua_pushstring(L, argv[i]), lua_rawseti(L, -2, i);
    lua_setfield(L, -2, "args");
    if (lua_pcall(L, 1, 1, 0)) {
        fprintf(stderr, "chore: %s\n", lua_tostring(L, -1));
        return 2;
    }
    int code = lua_tointeger(L, -1);
    lua_close(L);
    return code;
}
