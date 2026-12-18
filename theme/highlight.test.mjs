// Runs highlight.js on every real sample and a few tricky ones. The text must not change.
import assert from 'node:assert';
import { readFileSync, readdirSync } from 'node:fs';
const js = readFileSync(new URL('highlight.js', import.meta.url), 'utf8');
const root = new URL('../', import.meta.url);
const plain = (h) => h.replace(/<[^>]+>/g, '').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
const paint = (samples) => {
    const codes = samples.map(([run, textContent]) => ({ textContent, innerHTML: null, parentNode: { dataset: { run } } }));
    new Function('document', js)({ createElement: () => ({}), head: { appendChild() {} }, querySelectorAll: () => codes });
    return codes.map((c) => c.innerHTML);
};
const real = readdirSync(root).filter((f) => f.endsWith('.html')).flatMap((f) =>
    [...readFileSync(new URL(f, root), 'utf8').matchAll(/<pre data-(?:run|lang)="(\w+)"[^>]*><code>([\s\S]*?)<\/code>/g)].map((m) => [m[1], plain(m[2])]));
assert(real.length >= 99, `only ${real.length} samples found`);
paint(real).forEach((h, i) => { assert(h, `not coloured: ${real[i][0]}`); assert.equal(plain(h), real[i][1]); });

const s = (c, t) => `<span class="hl-${c}">${t}</span>`;
const cases = [
    ['rust', "&'a str", `&amp;${s('t', "'a")} ${s('t', 'str')}`],
    ['rust', "'a' 1..=x", `${s('s', "'a'")} ${s('n', '1')}..=x`],
    ['rust', 'r#"a "b" // c"#', s('s', 'r#"a "b" // c"#')],
    ['rust', 'println!("// no")', `${s('f', 'println')}!(${s('s', '"// no"')})`],
    ['rust', "'\\n' '\\''", `${s('s', "'\\n'")} ${s('s', "'\\''")}`],
    ['go', 'fmt.Println(`a "b`)', `fmt.${s('f', 'Println')}(${s('s', '`a "b`')})`],
    ['go', 'a /* "x */ b', `a ${s('c', '/* "x */')} b`],
    ['cpp', "1'000 'x'", `${s('n', "1'000")} ${s('s', "'x'")}`],
    ['cpp', '#include <vector>\nif (a < b)', `${s('k', '#include &lt;vector&gt;')}\n${s('k', 'if')} (a &lt; b)`],
    ['luau', 'type Id = number', `${s('k', 'type')} ${s('t', 'Id')} = ${s('t', 'number')}`],
    ['luau', 'type(x) -- type a', `${s('f', 'type')}(x) ${s('c', '-- type a')}`],
    ['luau', '--[=[ a ]] b ]=] 1_000', `${s('c', '--[=[ a ]] b ]=]')} ${s('n', '1_000')}`],
    ['luau', "a[b[1]] = 'it\\'s' .. `n {x}`", `a[b[${s('n', '1')}]] = ${s('s', "'it\\'s'")} .. ${s('s', '`n {x}`')}`],
    ['luau', '@native local', `${s('t', '@native')} ${s('k', 'local')}`],
    ['luau', 'type function partial(t)', `${s('k', 'type')} ${s('k', 'function')} ${s('f', 'partial')}(t)`],
    ['luau', 'local n: number? = s :: any', `${s('k', 'local')} n: ${s('t', 'number')}? = s :: ${s('t', 'any')}`],
    ['cpp', 'R"(a "q" b)" u8', `${s('s', 'R"(a "q" b)"')} u8`],
    ['sh', 'echo "$x" $# a#b # c', `echo ${s('s', '"$x"')} ${s('t', '$#')} a#b ${s('c', '# c')}`],
    ['lab', "if [ \\' = ${a#b} ]; then", `${s('k', 'if')} [ ${s('s', "\\'")} = ${s('t', '${a#b}')} ]; ${s('k', 'then')}`],
];
paint(cases).forEach((h, i) => assert.equal(h, cases[i][2]));
console.log(`ok: ${real.length} samples keep their text, ${cases.length} tricky cases`);
