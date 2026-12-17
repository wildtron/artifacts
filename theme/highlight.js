// Colours the code samples: each pre with a data-run or data-lang attribute naming its language.
// It only wraps words in <span>, so the text, and what you copy, stays the same.
// Check it with: node theme/highlight.test.mjs
// ponytail: one regex per language, not a parser. Nested block comments would be cut short.
(function(){
  var set=function(s){ return new Set(s.split(' ')); };
  var NUMBER=/\b\d(?:\w|'(?=\d)|\.(?=\d))*/, WORD=/[A-Za-z_]\w*/;
  var COMMENT=/\/\/[^\n]*|\/\*[\s\S]*?\*\//, STRING=/"(?:[^"\\]|\\[\s\S])*"/, CHAR=/'(?:[^'\\\n]|\\[^\n][^'\n]*)'/;
  var LANGS={
    rust:{ c:COMMENT, s:[/\b(?:br|cr|r)(#*)"[\s\S]*?"\1/, /\b[bc]"(?:[^"\\]|\\[\s\S])*"/, STRING, CHAR], t:[/#!?\[[^\]\n]*\]/, /'[a-z_]\w*/],
      words:set('as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type union unsafe use where while'),
      types:set('bool char f32 f64 i8 i16 i32 i64 i128 isize str u8 u16 u32 u64 u128 usize'), capitals:true },
    go:{ c:COMMENT, s:[/`[^`]*`/, STRING, CHAR], t:[],
      words:set('break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var true false nil iota'),
      types:set('any bool byte comparable complex64 complex128 error float32 float64 int int8 int16 int32 int64 rune string uint uint8 uint16 uint32 uint64 uintptr') },
    cpp:{ c:COMMENT, s:[/\b(?:u8|[uUL])?R"([^()\\\s]*)\([\s\S]*?\)\1"/, STRING, CHAR], k:/^[ \t]*#[ \t]*(?:include[ \t]*<[^>\n]+>|\w+)/, t:[],
      words:set('alignas alignof auto break case catch class co_await co_return co_yield concept const consteval constexpr constinit const_cast continue contract_assert decltype default delete do dynamic_cast else enum explicit export extern false final for friend goto if import inline module mutable namespace new noexcept nullptr operator override post pre private protected public reinterpret_cast requires return sizeof static static_assert static_cast struct switch template this thread_local throw true try typedef typename union using virtual volatile while'),
      types:set('bool char char8_t double float int int32_t int64_t long short signed size_t uint8_t uint32_t uint64_t unsigned void'), capitals:true },
    luau:{ c:/--\[(=*)\[[\s\S]*?\]\1\]|--[^\n]*/, s:[/\[(=*)\[[\s\S]*?\]\1\]/, /`(?:[^`\\]|\\[\s\S])*`/, STRING, /'(?:[^'\\\n]|\\[\s\S])*'/],
      k:/\b(?:export[ \t]+)?type(?=[ \t]+[A-Za-z_])/, t:[/@\w+/],   // "type Name = ..." is a keyword, "type(x)" is a call
      words:set('and break const continue do else elseif end false for function if in local nil not or repeat return self then true until while'),
      types:set('any boolean buffer never number string thread unknown vector'), capitals:true }
  };
  LANGS.gotest=LANGS.go;
  LANGS.sh=LANGS.lab={ c:/#[^\n]*/, s:[/\$?'[^']*'/, STRING, /\\[\s\S]/], t:[/\$(?:\w+|[#?@*!$-]|\{[^}\n]*\})/, /\d+#\w+/], w:/[A-Za-z_][\w.#-]*/,   // a # inside a word starts no comment
    words:set('if then elif else fi for while until do done case esac in function return exit local export declare readonly trap set shift break continue exec eval source'), types:new Set() };
  LANGS.c=Object.assign({},LANGS.cpp,{
    words:set('alignas alignof auto break case const constexpr continue default do else enum extern false for goto if inline nullptr register restrict return sizeof static static_assert struct switch thread_local true typedef typeof typeof_unqual union volatile while _Alignas _Alignof _Atomic _Generic _Noreturn _Static_assert _Thread_local'),
    types:set('bool char double float int int8_t int16_t int32_t int64_t intptr_t long ptrdiff_t short signed size_t ssize_t uint8_t uint16_t uint32_t uint64_t uintptr_t unsigned void FILE _BitInt') });
  var esc=function(s){ return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); };
  // Each language becomes a list of [class, pattern], tried in order at each place in the text.
  Object.keys(LANGS).forEach(function(name){
    var l=LANGS[name];
    l.rules=[['c',l.c]].concat(l.k?[['k',l.k]]:[], l.s.map(function(r){return ['s',r];}), l.t.map(function(r){return ['t',r];}), [['n',NUMBER],['',l.w||WORD]])
      .map(function(r){ return [r[0], new RegExp(r[1].source,'my')]; });
  });
  function wordClass(l,w,rest){
    if(l.words.has(w)) return 'k';
    if(l.types.has(w)||(l.capitals&&/^[A-Z]([A-Z0-9_]*[a-z]\w*)?$/.test(w))) return 't';
    return /^!?\(|^!\[/.test(rest)?'f':'';
  }
  function paint(l,text){
    var out='', i=0;
    scan: while(i<text.length){
      for(var r of l.rules){
        r[1].lastIndex=i;
        var m=r[1].exec(text);
        if(!m) continue;
        var w=m[0], cls=r[0]||wordClass(l,w,text.slice(i+w.length,i+w.length+2));
        out+=cls?'<span class="hl-'+cls+'">'+esc(w)+'</span>':esc(w);
        i+=w.length;
        continue scan;
      }
      out+=esc(text[i++]);
    }
    return out;
  }
  var css=document.createElement('style');
  css.textContent='.hl-k{color:var(--md-sys-color-primary);font-weight:600}.hl-s{color:var(--md-sys-color-success)}'
    +'.hl-n,.hl-t{color:var(--md-sys-color-tertiary)}.hl-f{color:var(--blue)}.hl-c{color:var(--md-sys-color-on-surface-variant);font-style:italic}';
  document.head.appendChild(css);
  document.querySelectorAll('pre[data-run] > code, pre[data-lang] > code').forEach(function(code){
    var d=code.parentNode.dataset, l=LANGS[d.run||d.lang];
    if(l) code.innerHTML=paint(l,code.textContent);
  });
})();
