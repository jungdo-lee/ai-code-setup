#!/usr/bin/env python3
"""PreToolUse hook: deny git commands that destroy uncommitted work or rewrite a remote.

Blocks: reset --hard, forced push, clean -f, and checkout/restore/switch that
discards working-tree changes. Plain commit, push, checkout <branch> and
restore --staged pass. The user can still run a blocked command by hand.
This catches the direct forms, not a git call hidden inside a script file or
another language, so it is a guard against mistakes and not a security boundary.
"""
import json, os, re, sys

SHELLS = {"sh", "bash", "zsh", "dash"}
PREFIX = {"sudo", "env", "command", "exec", "nohup", "time", "builtin", "xargs", "eval",
          "if", "then", "else", "elif", "do", "while", "until", "!", "{"}
GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_]\w*)\2")


def substitution(s, i):
    """s[i] is just after '$('. Return (inner text, index after the closing paren)."""
    depth, j, quote = 1, i, ""
    while j < len(s):
        c = s[j]
        if c == "\\" and quote != "'":
            j += 2
            continue
        if quote:
            if c == quote:
                quote = ""
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return s[i:j], j + 1
        j += 1
    return s[i:], len(s)


def split_heredocs(s):
    """Remove heredoc bodies. Return (text, bodies that are fed to a shell)."""
    out, fed, lines, i = [], [], s.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in HEREDOC.finditer(line):
            body = []
            while i < len(lines):
                cur = lines[i]
                i += 1
                if (cur.lstrip("\t") if m.group(1) else cur) == m.group(3):
                    break
                body.append(cur)
            if re.search(r"(^|[\s;|&(/])(%s)\b[^;|&]*$" % "|".join(SHELLS), line[:m.start()]):
                fed.append("\n".join(body))
    return "\n".join(out), fed


def commands(s):
    """Yield the word list of every simple command in s, including nested ones."""
    s = s.replace("\\\n", " ")
    s, nested = split_heredocs(s)
    words, word, started, i = [], "", False, 0
    skip = False  # the next word is a redirection target, not an argument
    found = []

    def end_word():
        nonlocal word, started, skip
        if started and not skip:
            words.append(word)
        if started:
            skip = False
        word, started = "", False

    def end_command():
        nonlocal words, skip
        end_word()
        skip = False
        if words:
            found.append(words)
        words = []

    while i < len(s):
        c = s[i]
        if c == "'":
            j = s.find("'", i + 1)
            j = len(s) if j < 0 else j
            word, started, i = word + s[i + 1:j], True, j + 1
        elif c == '"':
            started, i = True, i + 1
            while i < len(s) and s[i] != '"':
                if s[i] == "\\" and i + 1 < len(s):
                    word, i = word + s[i + 1], i + 2
                elif s.startswith("$(", i):
                    inner, i = substitution(s, i + 2)
                    nested.append(inner)
                    word += "$()"
                elif s[i] == "`":
                    j = s.find("`", i + 1)
                    j = len(s) if j < 0 else j
                    nested.append(s[i + 1:j])
                    i = j + 1
                else:
                    word, i = word + s[i], i + 1
            i += 1
        elif c == "\\" and i + 1 < len(s):
            word, started, i = word + s[i + 1], True, i + 2
        elif s.startswith("$(", i):
            inner, i = substitution(s, i + 2)
            nested.append(inner)
            word, started = word + "$()", True
        elif c == "`":
            j = s.find("`", i + 1)
            j = len(s) if j < 0 else j
            nested.append(s[i + 1:j])
            started, i = True, j + 1
        elif c == "#" and not started:
            j = s.find("\n", i)
            i = len(s) if j < 0 else j
        elif c in "<>":
            if word.isdigit():
                word, started = "", False
            end_word()
            while i < len(s) and s[i] in "<>&|":
                i += 1
            skip = True
        elif c in ";|&()\n":
            end_command()
            i += 1
        elif c in " \t\r":
            end_word()
            i += 1
        else:
            word, started, i = word + c, True, i + 1
    end_command()
    yield from found
    for inner in nested:
        yield from commands(inner)


def short(args, letter):
    return any(re.match(r"-[A-Za-z]*%s" % letter, a) and not a.startswith("--") for a in args)


def check_git(args, cwd):
    """args: words after 'git'. Return a reason to block, or None."""
    i = 0
    if len(args) > 1 and args[0] == "-C":
        cwd = os.path.join(cwd, args[1])
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_VALUE_OPTS else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    opts = rest[:rest.index("--")] if "--" in rest else rest
    if sub == "reset" and any(re.fullmatch(r"--ha(r|rd)?", a) for a in opts):
        return "git reset --hard discards uncommitted changes"
    if sub == "push":
        if any(a.startswith("--force") and a != "--force-if-includes" for a in opts) or short(opts, "f"):
            return "a forced push overwrites the remote branch"
        if any(a.startswith("+") for a in rest):
            return "a '+' refspec is a forced push and overwrites the remote branch"
    if sub == "clean" and ("--force" in opts or short(opts, "f")) and not ("--dry-run" in opts or short(opts, "n")):
        return "git clean -f permanently deletes untracked files"
    if sub == "checkout":
        if "--" in rest and rest[rest.index("--") + 1:]:
            return "git checkout -- <path> discards uncommitted changes in those files"
        if "--force" in opts or short(opts, "f"):
            return "git checkout --force discards uncommitted changes"
        # without "--", a name is a file if it cannot be a branch or exists on disk
        names = [a for a in opts if not a.startswith("-")]
        makes_branch = short(opts, "[bBt]") or "--orphan" in opts or "--track" in opts
        if names and not makes_branch and "--ours" not in opts and "--theirs" not in opts:
            if len(names) > 1 or names[0].startswith((".", ":")) or os.path.exists(os.path.join(cwd, names[0])):
                return "git checkout <file> discards uncommitted changes in those files"
    if sub == "restore":
        staged = "--staged" in opts or short(opts, "S")
        worktree = "--worktree" in opts or short(opts, "W")
        if rest and "--help" not in opts and (worktree or not staged):
            return "git restore discards uncommitted changes in those files"
    if sub == "switch" and ("--force" in opts or "--discard-changes" in opts or short(opts, "f")):
        return "git switch --force discards uncommitted changes"
    return None


def check(command, cwd="/", depth=0):
    for words in commands(command):
        i = 0
        while i < len(words):
            w = words[i]
            name = os.path.basename(w)
            if name == "git":
                reason = check_git(words[i + 1:], cwd)
                if reason:
                    return reason
                break
            if name in SHELLS and depth < 5:
                for j in range(i + 1, len(words) - 1):
                    if re.fullmatch(r"-[A-Za-z]*c", words[j]):
                        reason = check(words[j + 1], cwd, depth + 1)
                        if reason:
                            return reason
                break
            if name == "eval" and depth < 5:
                reason = check(" ".join(words[i + 1:]), cwd, depth + 1)
                if reason:
                    return reason
                break
            # step over assignments, wrappers and the wrappers' own options
            if name in PREFIX or re.match(r"[A-Za-z_]\w*=", w) or (i and w.startswith("-")):
                i += 1
                continue
            break
    return None


def main():
    try:
        data = json.load(sys.stdin)
        command = (data.get("tool_input") or {}).get("command") or ""
        cwd = data.get("cwd") or "/"
    except Exception:
        return
    if "git" not in command:
        return
    reason = check(command, cwd)
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"Blocked by git-guard: {reason}. Do not try another way to get the same effect. "
                "If the user wants it, give them the exact command to run themselves; "
                "otherwise use a non-destructive option (commit, stash or a new branch).")}}))


if __name__ == "__main__":
    main()
