--!strict
-- The logic of chore. It talks to the world only through the host table, so test.luau can test it with a fake one.

export type Task = {
	desc: string?,
	deps: { string }?,
	run: (string | { string })?,
	inputs: { string }?,
	outputs: { string }?,
}
export type Tasks = { [string]: Task }
export type Host = {
	args: { string },
	run: (string) -> number,
	mtime: (string) -> number?,
	load: (string) -> any,
	stderr: (string) -> (),
}

local M = {}

local FIELDS = { desc = "string", deps = "list", run = "command", inputs = "list", outputs = "list" }

local function isList(v: any): boolean
	if type(v) ~= "table" then
		return false
	end
	local n = 0
	for _, x in v do
		if type(x) ~= "string" then
			return false
		end
		n += 1
	end
	return n == #v -- no holes, and no keys that are not 1 to n
end

-- Checks what the task file returned. Gives the tasks, or nil and the first mistake.
function M.check(file: any): (Tasks?, string?)
	if type(file) ~= "table" then
		return nil, `the task file must return a table, not {typeof(file)}`
	end
	local names = {}
	for name in file do
		table.insert(names, tostring(name))
	end
	table.sort(names)
	for _, name in names do
		local t = file[name]
		if type(t) ~= "table" then
			return nil, `task {name} must be a table`
		end
		local keys = {}
		for k in t do
			table.insert(keys, tostring(k))
		end
		table.sort(keys)
		for _, k in keys do
			local kind = FIELDS[k]
			local v = t[k]
			if not kind then
				return nil, `task {name} has an unknown field {k}`
			elseif kind == "string" and type(v) ~= "string"
				or kind == "list" and not isList(v)
				or kind == "command" and type(v) ~= "string" and not isList(v)
			then
				return nil, `task {name}: {k} must be a {kind == "list" and "list of strings" or kind == "command" and "string or a list of strings" or "string"}`
			end
		end
		for _, d in t.deps or {} do
			if file[d] == nil then
				return nil, `task {name} needs {d}, and there is no such task`
			end
		end
	end
	return file :: Tasks, nil
end

-- The tasks to do for the goals, each after the tasks it needs, each once.
function M.order(tasks: Tasks, goals: { string }): ({ string }?, string?)
	local done: { [string]: boolean } = {}
	local path: { string } = {}
	local result: { string } = {}
	local function visit(name: string): string?
		if done[name] then
			return nil
		end
		if not tasks[name] then
			return `no task named {name}`
		end
		local at = table.find(path, name)
		if at then
			table.insert(path, name)
			return "a cycle: " .. table.concat(path, " -> ", at)
		end
		table.insert(path, name)
		for _, d in tasks[name].deps or {} do
			local err = visit(d)
			if err then
				return err
			end
		end
		table.remove(path)
		done[name] = true
		table.insert(result, name)
		return nil
	end
	for _, g in goals do
		local err = visit(g)
		if err then
			return nil, err
		end
	end
	return result, nil
end

-- Does the task have to run? Not if every output exists and none is older than an input.
function M.stale(task: Task, mtime: (string) -> number?): boolean
	local outputs = task.outputs or {}
	if #outputs == 0 then
		return true
	end
	local oldest = math.huge
	for _, o in outputs do
		local t = mtime(o)
		if not t then
			return true
		end
		oldest = math.min(oldest, t)
	end
	for _, i in task.inputs or {} do
		local t = mtime(i)
		if not t or t > oldest then
			return true -- a missing input: let the command say what is wrong
		end
	end
	return false
end

local USAGE = "usage: chore [-f FILE] [-n] [-l] [TASK...]\n"

function M.main(host: Host): number
	local file, dry, list = "chore.luau", false, false
	local goals: { string } = {}
	local i = 1
	while i <= #host.args do
		local a = host.args[i]
		if a == "-f" and host.args[i + 1] then
			file = host.args[i + 1]
			i += 1
		elseif a == "-n" then
			dry = true
		elseif a == "-l" then
			list = true
		elseif a:sub(1, 1) == "-" then
			host.stderr(USAGE)
			return 2
		else
			table.insert(goals, a)
		end
		i += 1
	end
	local ok, loaded = pcall(host.load, file)
	local tasks, err = M.check(if ok then loaded else nil)
	if not ok then
		err = tostring(loaded)
	end
	if not tasks then
		host.stderr(`chore: {file}: {err}\n`)
		return 2
	end
	if list or #goals == 0 and not tasks.default then
		local names = {}
		for name in tasks do
			table.insert(names, name)
		end
		table.sort(names)
		for _, name in names do
			print(if tasks[name].desc then `{name}  {tasks[name].desc}` else name)
		end
		return 0
	end
	if #goals == 0 then
		goals = { "default" }
	end
	local todo, why = M.order(tasks, goals)
	if not todo then
		host.stderr(`chore: {why}\n`)
		return 2
	end
	for _, name in todo do
		local task = tasks[name]
		if not M.stale(task, host.mtime) then
			print(`chore: {name} is up to date`)
			continue
		end
		local run = task.run or {}
		for _, cmd in if type(run) == "string" then { run } else run do
			print("> " .. cmd)
			if not dry then
				local code = host.run(cmd)
				if code ~= 0 then
					host.stderr(`chore: {name} failed: {cmd} exited with {code}\n`)
					return 1
				end
			end
		end
	end
	return 0
end

return M
