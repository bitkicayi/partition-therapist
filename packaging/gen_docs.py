"""Writes the man page and the bash completion from the argparse parser, so they can't drift.

    python3 packaging/gen_docs.py man en      > partition-therapist.8
    python3 packaging/gen_docs.py man tr      > partition-therapist.tr.8
    python3 packaging/gen_docs.py completion  > partition-therapist.bash
    python3 packaging/gen_docs.py completion zsh   > _partition-therapist
    python3 packaging/gen_docs.py completion fish  > partition-therapist.fish
"""
from __future__ import annotations

import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from partition_therapist import __version__, cli, i18n  # noqa: E402
from partition_therapist.clean import TARGET_IDS  # noqa: E402
from partition_therapist.i18n import _  # noqa: E402

COMMON = {"--lang", "--demo", "-h", "--help"}   # shown once, not under every command


def _parser(lang: str):
    i18n.set_lang(lang)
    ap = cli.build_parser()
    sub = next(a for a in ap._actions if isinstance(a, argparse._SubParsersAction))
    helps = {c.dest: c.help for c in sub._choices_actions}
    return ap, sub.choices, helps


def _roff(text: str) -> str:
    out = text.replace("\\", "\\e").replace("-", "\\-")
    return "\n".join(("\\&" + ln) if ln.startswith((".", "'")) else ln for ln in out.splitlines())


def _opt_line(a: argparse.Action) -> str:
    flags = ", ".join(f"\\fB{_roff(o)}\\fR" for o in a.option_strings)
    if a.nargs == 0:
        return flags
    meta = a.metavar or (a.dest.upper() if a.option_strings else a.dest)
    if a.choices:
        meta = "{" + ",".join(a.choices) + "}"
    return f"{flags} \\fI{_roff(str(meta))}\\fR"


SECTIONS = {
    "en": dict(name="NAME", synopsis="SYNOPSIS", desc="DESCRIPTION", cmds="COMMANDS", opts="OPTIONS",
               ex="EXAMPLES", files="FILES", exit="EXIT STATUS", see="SEE ALSO", bugs="BUGS", targets="Targets:"),
    "tr": dict(name="AD", synopsis="KULLANIM", desc="AÇIKLAMA", cmds="KOMUTLAR", opts="SEÇENEKLER",
               ex="ÖRNEKLER", files="DOSYALAR", exit="ÇIKIŞ DURUMU", see="AYRICA BAKINIZ", bugs="HATALAR",
               targets="Hedefler:"),
}

TEXT = {
    "en": dict(
        name="disk therapy for ubuntu and debian servers",
        desc_more="Read\\-only until asked. Every change is shown before it runs, confirmed before it starts, "
                  "and logged with its exit code. It never shrinks, moves or deletes a partition.",
        files=[("/var/log/partition\\-therapist.log", "every command it ran, and how it ended"),
               ("/var/lib/partition\\-therapist/history.jsonl", "the diary \\fBwatch\\fR reads; one line a day"),
               ("/var/lib/partition\\-therapist/dirs.jsonl", "sizes of the big directories, for what grew; root only"),
               ("/var/lib/partition\\-therapist/backups/", "partition tables and lvm metadata, saved before \\fBgrow\\fR"),
               ("~/.local/state/partition\\-therapist/", "the same, when it runs without root; "
                "\\fIhome.jsonl\\fR is what the notifications know about your home"),
               ("~/.config/systemd/user/partition\\-therapist\\-notify.*", "the timer behind \\fBwatch \\-\\-notify on\\fR")],
        exit=[("0", "nothing critical"), ("1", "something critical (status, health), something filling up "
              "within \\fB\\-\\-days\\fR (watch), or a change that failed"), ("2", "a command line it didn't understand")],
        bugs="It won't text your ex. That one is by design.",
        env="Language: \\fB\\-\\-lang\\fR, then \\fBPT_LANG\\fR, \\fBLC_ALL\\fR, \\fBLC_MESSAGES\\fR, \\fBLANG\\fR "
            "(anything starting with tr is Turkish).",
    ),
    "tr": dict(
        name="ubuntu ve debian sunucuları için disk terapisi",
        desc_more="İstenmedikçe sadece okur. Her değişiklik çalışmadan önce gösterilir, başlamadan önce onaylanır "
                  "ve çıkış koduyla birlikte kaydedilir. Hiçbir bölümü küçültmez, taşımaz ya da silmez.",
        files=[("/var/log/partition\\-therapist.log", "çalıştırdığı her komut ve nasıl bittiği"),
               ("/var/lib/partition\\-therapist/history.jsonl", "\\fBwatch\\fR'ın okuduğu defter; günde bir satır"),
               ("/var/lib/partition\\-therapist/dirs.jsonl", "büyük dizinlerin boyutları, neyin büyüdüğü için; yalnızca root"),
               ("/var/lib/partition\\-therapist/backups/", "\\fBgrow\\fR öncesi kaydedilen bölüm tabloları ve LVM metadata'sı"),
               ("~/.local/state/partition\\-therapist/", "root olmadan çalıştığında aynıları; "
                "\\fIhome.jsonl\\fR bildirimlerin ev klasörün hakkında bildikleri"),
               ("~/.config/systemd/user/partition\\-therapist\\-notify.*", "\\fBwatch \\-\\-notify on\\fR'ın kurduğu zamanlayıcı")],
        exit=[("0", "kritik bir şey yok"), ("1", "kritik bir şey var (status, health), \\fB\\-\\-days\\fR içinde dolacak "
              "bir şey var (watch) ya da bir değişiklik başarısız oldu"), ("2", "anlamadığı bir komut satırı")],
        bugs="Eski sevgiline mesaj atmaz. Bu bilinçli bir tasarım kararı.",
        env="Dil: \\fB\\-\\-lang\\fR, sonra \\fBPT_LANG\\fR, \\fBLC_ALL\\fR, \\fBLC_MESSAGES\\fR, \\fBLANG\\fR "
            "(tr ile başlayan her şey Türkçe).",
    ),
}


def man(lang: str) -> str:
    ap, cmds, helps = _parser(lang)
    S, T = SECTIONS[lang], TEXT[lang]
    date = datetime.date.today().isoformat()
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        date = datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc).date().isoformat()
    L = ['.\\" -*- coding: UTF-8 -*-',
         f'.TH PARTITION\\-THERAPIST 8 "{date}" "partition\\-therapist {__version__}"',
         f".SH {S['name']}",
         f"partition\\-therapist, therapist \\- {T['name']}",
         f".SH {S['synopsis']}",
         "\\fBtherapist\\fR [\\fB\\-\\-lang\\fR \\fIen\\fR|\\fItr\\fR] [\\fB\\-\\-demo\\fR] "
         f"[\\fI{_('help_metavar')}\\fR] [\\fI{S['opts']}\\fR]",
         f".SH {S['desc']}",
         _roff(_("app_desc")), ".PP", T["desc_more"], ".PP", T["env"],
         f".SH {S['opts']}"]
    for a in ap._actions:
        if a.option_strings and a.help != argparse.SUPPRESS:
            L += [".TP", _opt_line(a), _roff(a.help or "")]
    L.append(f".SH {S['cmds']}")
    for name, p in cmds.items():
        L += [".TP", f"\\fB{name}\\fR", _roff(helps.get(name) or "")]
        for a in p._actions:
            if COMMON & set(a.option_strings):
                continue
            if a.option_strings:
                L += [".RS", ".TP", _opt_line(a), _roff(a.help or ""), ".RE"]
            elif a.help:
                L += [".RS", ".TP", f"\\fI{_roff(str(a.metavar or a.dest))}\\fR", _roff(a.help), ".RE"]
        if name == "clean":
            L += [".RS", ".PP", f"{S['targets']} " + ", ".join(f"\\fB{_roff(t)}\\fR" for t in TARGET_IDS) + ".", ".RE"]
    L.append(f".SH {S['ex']}")
    epilog = _("help_epilog").split("\n\n")
    for ln in epilog[0].splitlines()[1:]:
        cmd, _sp, what = ln.strip().partition("   ")
        L += [".TP", f"\\fB{_roff(cmd.strip())}\\fR", _roff(what.strip())]
    L.append(f".SH {S['files']}")
    for f, what in T["files"]:
        L += [".TP", f"\\fI{f}\\fR", what]
    L.append(f".SH {S['exit']}")
    for code, what in T["exit"]:
        L += [".TP", f"\\fB{code}\\fR", what]
    L += [f".SH {S['bugs']}", T["bugs"],
          ".br", "https://github.com/bitkicayi/partition\\-therapist/issues",
          f".SH {S['see']}",
          "\\fBdf\\fR(1), \\fBdu\\fR(1), \\fBlsblk\\fR(8), \\fBsmartctl\\fR(8), \\fBgrowpart\\fR(1), "
          "\\fBlvextend\\fR(8), \\fBmdadm\\fR(8), \\fBjournalctl\\fR(1)"]
    return "\n".join(L) + "\n"


def _choices(p, flag: str) -> list[str]:
    return next(list(a.choices) for a in p._actions if flag in a.option_strings)


def completion() -> str:
    _ap, cmds, _h = _parser("en")
    per_cmd = []
    for name, p in cmds.items():
        opts = sorted({o for a in p._actions for o in a.option_strings if o not in ("-h",)})
        words = " ".join(opts)
        if name == "clean":
            words += " " + " ".join(TARGET_IDS)
        if name == "help":
            words += " " + " ".join(n for n in cmds if n != "help")
        takes = " ".join(o for a in p._actions if a.nargs != 0 for o in a.option_strings if o != "--lang")
        files = " ".join(o for a in p._actions if a.metavar == "FILE" for o in a.option_strings)
        per_cmd.append(f'        {name}) words="{words}"; takes=" {takes} "; files=" {files} " ;;')
    return f"""# bash completion for partition-therapist and therapist {__version__}.
# generated from the argument parser by packaging/gen_docs.py; edit that, not this.
_partition_therapist() {{
    local cur="${{COMP_WORDS[COMP_CWORD]}}" prev="${{COMP_WORDS[COMP_CWORD-1]}}"
    local commands="{' '.join(cmds)}"
    local cmd="" words="" takes="" files="" i
    for ((i = 1; i < COMP_CWORD; i++)); do
        case "${{COMP_WORDS[i]}}" in
            --lang) ((i++)) ;;
            -*) ;;
            *) cmd="${{COMP_WORDS[i]}}"; break ;;
        esac
    done
    if [[ $prev == --lang ]]; then
        COMPREPLY=($(compgen -W "{' '.join(i18n.LANGS)}" -- "$cur"))
        return
    fi
    if [[ -z $cmd ]]; then
        COMPREPLY=($(compgen -W "$commands --lang --demo --version --help" -- "$cur"))
        return
    fi
    case "$cmd" in
{chr(10).join(per_cmd)}
    esac
    if [[ $files == *" $prev "* ]]; then
        compopt -o filenames 2>/dev/null
        COMPREPLY=($(compgen -f -- "$cur"))
        return
    fi
    if [[ $cmd == watch && $prev == --notify ]]; then
        COMPREPLY=($(compgen -W "{' '.join(_choices(cmds['watch'], '--notify'))}" -- "$cur"))
        return
    fi
    [[ $takes == *" $prev "* ]] && return    # it wants a number here, not a word
    if [[ $cmd == usage && $cur != -* ]]; then
        compopt -o filenames 2>/dev/null
        COMPREPLY=($(compgen -d -- "$cur"))
        return
    fi
    COMPREPLY=($(compgen -W "$words" -- "$cur"))
}}
complete -F _partition_therapist partition-therapist therapist
"""


def _opts(p):
    """(flags, help, kind) per option of a subcommand; kind is flag, number or file."""
    out = []
    for a in p._actions:
        if not a.option_strings or set(a.option_strings) & {"-h", "--help"}:
            continue
        kind = "flag" if a.nargs == 0 else "file" if a.metavar == "FILE" else "lang" if a.choices else "number"
        out.append((a.option_strings, (a.help or "").replace("%%", "%"), kind))
    return out


def _sq(text: str) -> str:
    """single-quoted, the posix way; zsh and fish (3.x) both read 'it'\\''s' as it's"""
    return "'" + text.replace("'", "'\\''") + "'"


def zsh_completion() -> str:
    _ap, cmds, helps = _parser("en")
    esc = lambda t: t.replace("\\", "\\\\").replace(":", "\\:")  # noqa: E731
    L = ["#compdef partition-therapist therapist",
         f"# zsh completion for partition-therapist {__version__}.",
         "# generated from the argument parser by packaging/gen_docs.py; edit that, not this.",
         "_partition_therapist() {",
         "    local -a commands opts targets",
         "    commands=(" + " ".join(_sq(f"{n}:{esc(helps.get(n) or '')}") for n in cmds) + ")",
         "    targets=(" + " ".join(TARGET_IDS) + ")",
         '    local cmd="" i prev="${words[CURRENT-1]}"',
         "    for (( i = 2; i < CURRENT; i++ )); do",
         '        case "${words[i]}" in',
         "            --lang) (( i++ )) ;;",
         "            -*) ;;",
         '            *) cmd="${words[i]}"; break ;;',
         "        esac",
         "    done",
         f"    if [[ $prev == --lang ]]; then compadd -- {' '.join(i18n.LANGS)}; return; fi",
         "    if [[ -z $cmd ]]; then",
         "        if [[ $PREFIX == -* ]]; then compadd -- --lang --demo --version --help",
         "        else _describe command commands; fi",
         "        return",
         "    fi",
         '    case "$cmd" in']
    for name, p in cmds.items():
        o = _opts(p)
        values = [f for flags, _h, k in o if k == "number" for f in flags]
        files = [f for flags, _h, k in o if k == "file" for f in flags]
        L.append(f"        {name})")
        if files:
            L.append(f"            [[ $prev == ({'|'.join(files)}) ]] && {{ _files; return }}")
        if values:
            L.append(f"            [[ $prev == ({'|'.join(values)}) ]] && return    # a number goes here")
        if name == "watch":
            L.append(f"            [[ $prev == --notify ]] && {{ compadd -- {' '.join(_choices(p, '--notify'))}; return }}")
        L.append("            opts=(" + " ".join(_sq(f"{f}:{esc(h)}") for flags, h, _k in o for f in flags)
                 + " '--help:show this help')")
        rest = {"clean": "_describe target targets", "help": "_describe command commands",
                "usage": "_files -/"}.get(name)
        if rest:
            L.append(f"            if [[ $PREFIX == -* ]]; then _describe option opts; else {rest}; fi")
        else:
            L.append("            _describe option opts")
        L.append("            ;;")
    L += ["    esac", "}", '_partition_therapist "$@"', ""]
    return "\n".join(L)


def fish_completion() -> str:
    _ap, cmds, helps = _parser("en")
    names = " ".join(cmds)
    L = [f"# fish completion for partition-therapist {__version__}.",
         "# generated from the argument parser by packaging/gen_docs.py; edit that, not this.",
         "for prog in partition-therapist therapist",
         "    complete -c $prog -f",
         f"    complete -c $prog -l lang -x -a {_sq(' '.join(i18n.LANGS))} -d {_sq(_('h_lang'))}",
         f"    complete -c $prog -l demo -d {_sq(_('h_demo'))}",
         f"    complete -c $prog -n {_sq('not __fish_seen_subcommand_from ' + names)} -l version -d {_sq(_('h_version'))}"]
    for name in cmds:
        L.append(f"    complete -c $prog -n {_sq('not __fish_seen_subcommand_from ' + names)} -a {name} "
                 f"-d {_sq(helps.get(name) or '')}")
    for name, p in cmds.items():
        cond = _sq("__fish_seen_subcommand_from " + name)
        for flags, h, kind in _opts(p):
            if flags == ["--lang"] or flags == ["--demo"]:
                continue
            spec = " ".join(f"-l {f[2:]}" if f.startswith("--") else f"-s {f[1:]}" for f in flags)
            if flags == ["--notify"]:
                h_args = _sq(" ".join(_choices(p, "--notify")))
                L.append(f"    complete -c $prog -n {cond} -l notify -x -a {h_args} -d {_sq(h)}")
                continue
            arg = {"flag": "", "number": " -x", "file": " -r -F", "lang": " -x"}[kind]
            L.append(f"    complete -c $prog -n {cond} {spec}{arg} -d {_sq(h)}")
        if name == "clean":
            L.append(f"    complete -c $prog -n {cond} -a {_sq(' '.join(TARGET_IDS))}")
        if name == "help":
            L.append(f"    complete -c $prog -n {cond} -a {_sq(' '.join(n for n in cmds if n != 'help'))}")
        if name == "usage":
            L.append(f"    complete -c $prog -n {cond} -a '(__fish_complete_directories)'")
    L += ["end", ""]
    return "\n".join(L)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "man" and sys.argv[2] in i18n.LANGS:
        sys.stdout.write(man(sys.argv[2]))
    elif len(sys.argv) == 2 and sys.argv[1] == "completion":
        sys.stdout.write(completion())
    elif len(sys.argv) == 3 and sys.argv[1] == "completion" and sys.argv[2] in ("bash", "zsh", "fish"):
        sys.stdout.write({"bash": completion, "zsh": zsh_completion, "fish": fish_completion}[sys.argv[2]]())
    else:
        sys.exit(__doc__)
