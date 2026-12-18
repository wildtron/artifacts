--!strict
-- Tests the logic without the host: luau test.luau
local R = require("./runner")

local failed = 0
local function check(what: string, got: any, want: any)
	if got ~= want then
		failed += 1
		print(`FAIL {what}: got {got}, want {want}`)
	end
end
local function joined(list: { string }?): string?
	return if list then table.concat(list, " ") else nil
end

local tasks = { a = {}, b = { deps = { "a" } }, c = { deps = { "a", "b" } } }
check("order", joined((R.order(tasks, { "c" }))), "a b c")
check("each once", joined((R.order(tasks, { "c", "b", "a" }))), "a b c")
local _, err = R.order({ x = { deps = { "y" } }, y = { deps = { "x" } } }, { "x" })
check("cycle", err, "a cycle: x -> y -> x")
_, err = R.order(tasks, { "nope" })
check("unknown", err, "no task named nope")

local times: { [string]: number } = { src = 1, out = 2 }
local function mtime(p: string): number?
	return times[p]
end
check("fresh", R.stale({ inputs = { "src" }, outputs = { "out" } }, mtime), false)
check("old", R.stale({ inputs = { "src" }, outputs = { "out", "src" } }, mtime), false)
times.src = 3
check("changed", R.stale({ inputs = { "src" }, outputs = { "out" } }, mtime), true)
check("no output yet", R.stale({ outputs = { "gone" } }, mtime), true)
check("no outputs at all", R.stale({}, mtime), true)

_, err = R.check({ a = { dep = {} } })
check("typo", err, "task a has an unknown field dep")
_, err = R.check({ a = { deps = { "b", nil, "c" } } })
check("hole", err, "task a: deps must be a list of strings")
check("good file", (R.check({ a = { run = { "x", "y" }, desc = "d" } })) ~= nil, true)

print(if failed == 0 then "all tests pass" else `{failed} failed`)
if failed > 0 then
	error("tests failed")
end
