# tui.sh: a tiny terminal UI library for Bash 5.3, written from scratch.
# The only outside program it uses is stty. Source it, then call tui_init.
#
#   tui_init              raw mode, alternate screen. Everything is put back by itself on exit,
#                         Ctrl-C, SIGTERM and SIGHUP (trap), so you never call tui_exit yourself.
#   tui_put ROW TEXT      set one screen row (TEXT may contain escape codes)
#   tui_cursor ROW COL    show the cursor there (1-based); without it the cursor is hidden
#   tui_flush             draw the rows that changed since the last flush
#   tui_key [SECONDS]     wait for a key (forever, or that long). Sets KEY: one character, or a name such as up, enter, esc,
#                         bs, ctrl-n, resize. Returns 1 on timeout. Run with a UTF-8 locale.
#
# Limit: Bash is slow at per-cell work, so the unit here is the row, not the cell.

TUI_ROWS=24 TUI_COLS=80
KEY=
declare -a _back=() _front=()
_saved_stty= _cursor= _winch=0

tui_init() {
    exec 3<>/dev/tty || { echo "no terminal" >&2; exit 1; }   # fd 3 is the terminal, whatever stdin and stdout are
    _saved_stty=$(stty -g <&3)
    stty raw -echo <&3                                        # no line editing, no Ctrl-C signal, no output changes
    printf '\e[?1049h\e[?25l\e[2J' >&3                        # alternate screen, hide cursor
    trap tui_exit EXIT                                        # runs on every way out of the script
    trap 'exit 130' INT HUP QUIT
    trap 'exit 143' TERM
    trap '_winch=1' WINCH
    tui_size
}

tui_exit() {
    trap - EXIT
    printf '\e[0m\e[?25h\e[?1049l' >&3
    stty "$_saved_stty" <&3
}

tui_size() { read -r TUI_ROWS TUI_COLS < <(stty size <&3); }

tui_clear()  { _back=(); _cursor=; }
tui_put()    { _back[$1]=$2; }
tui_cursor() { _cursor="\e[$1;$2H\e[?25h"; }

tui_flush() {
    local out= r
    for ((r = 0; r < TUI_ROWS; r++)); do
        [[ ${_back[r]-} == "${_front[r]-}" ]] && continue
        out+="\e[$((r + 1));1H${_back[r]-}\e[0m\e[K"          # move there, draw, erase the rest of the row
        _front[r]=${_back[r]-}
    done
    out+=${_cursor:-"\e[?25l"}
    printf '%b' "$out" >&3                                    # one write for the whole frame
}

tui_key() {
    local c rest seq ch code
    KEY=
    while ! IFS= read -rsN1 -t "${1:-0.2}" c <&3; do          # wait in short slices: bash's read does not return when a trap runs
        if ((_winch)); then
            _winch=0; tui_size; _front=(); printf '\e[2J' >&3
            KEY=resize; return 0
        fi
        [[ -n ${1-} ]] && return 1                            # the caller's own timeout ran out
    done
    case $c in
    $'\e')
        IFS= read -rsN1 -t 0.025 rest <&3 || { KEY=esc; return 0; }   # a real Esc key is followed by nothing
        if [[ $rest != '[' && $rest != O ]]; then KEY=esc; return 0; fi
        seq=$rest
        while IFS= read -rsN1 -t 0.025 ch <&3; do
            seq+=$ch
            [[ $ch == [@-~] ]] && break                       # the final byte of a sequence is in @ to ~
        done
        case $seq in
        '[A' | OA) KEY=up ;;      '[B' | OB) KEY=down ;;
        '[C' | OC) KEY=right ;;   '[D' | OD) KEY=left ;;
        '[H' | OH | '[1~') KEY=home ;;  '[F' | OF | '[4~') KEY=end ;;
        '[3~') KEY=delete ;;      '[5~') KEY=pgup ;;     '[6~') KEY=pgdn ;;
        *) KEY=unknown ;;
        esac ;;
    $'\r' | $'\n') KEY=enter ;;
    $'\x7f' | $'\b') KEY=bs ;;
    $'\t') KEY=tab ;;
    [$'\x01'-$'\x1a'])                                        # Ctrl-A is 1 ... Ctrl-Z is 26
        printf -v code '%d' "'$c"
        printf -v KEY 'ctrl-\\x%x' $((code + 96))
        printf -v KEY '%b' "$KEY" ;;
    *) KEY=$c ;;
    esac
}
