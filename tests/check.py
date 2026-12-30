"""Checks the rules in AGENTS.md: runs ruff, mypy, import-linter and Go's own tools, then looks for what they cannot see.

  ./dev check
  python3 tests/check.py changes      only if this branch says what it changes. GitHub runs that for every pull request
"""
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE, CHAT = ROOT / "core", ROOT / "core" / "built-in" / "apps" / "Chat"
PLACES = {"server": CORE / "server", "chat": CHAT / "chat", "repair": CORE / "repair"}        # where packages are. Each place has one file that connects them
CONNECTS = (CORE / "server" / "main.py", CHAT / "main.py", CORE / "repair" / "main.py")
TOOLS = {"ruff": ["check", "--quiet", "--no-cache", "--output-format", "concise", "."], "mypy": ["--no-error-summary"], "lint-imports": ["--no-cache", "--no-logo"]}
GO = {"gofmt": ["-l", "."], "go": ["vet", "./..."], "govulncheck": ["./..."]}
FIXTURES = {"monkeypatch", "mocker"}        # what pytest calls its ways to mock
PAGE_ONLY = r"\bfetch\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|postMessage|\bparent\b|\bimport\(|/api/"
MUTABLE = (ast.List, ast.Dict, ast.Set, ast.Call, ast.ListComp, ast.DictComp, ast.SetComp)
NOTES, MAIN = "core/changes", "origin/main"
NOTE = r"(added|changed|fixed|removed|internal): \S.*\n(\n\s*\S[\s\S]*)?"
wrong: list[str] = []


def say(file, node, text):
    wrong.append(f"{file.relative_to(ROOT)}:{getattr(node, 'lineno', node)}: {text}")


def package(file):
    """The package a file is in, if any, such as server.web."""
    for place, folder in PLACES.items():
        if folder in file.parents and file.parent != folder:
            return f"{place}.{file.relative_to(folder).parts[0]}"
    return None


def imported(tree):
    """What a file takes from packages: (package, name)."""
    return {(n.module, a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.module.partition(".")[0] in PLACES for a in n.names}


def check_given(file, tree):
    """A package is given what it depends on, and keeps nothing that changes outside its objects."""
    taken = {name for _, name in imported(tree)}
    documentation = {n.body[0].value for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef))
                     and n.body and isinstance(n.body[0], ast.Expr)}
    for node in ast.walk(tree):
        if getattr(node, "id", "") == "__file__":
            say(file, node, "only main.py knows folders and addresses. Pass this in")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in documentation:
            if re.search(r"/(home|core|run/novum)\b|https?://\w", node.value):
                say(file, node, "only main.py knows folders and addresses. Pass this in")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in taken and node.func.id[0].isupper():
            say(file, node, f"only main.py makes a {node.func.id}. Pass it in")
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value and file.name != "__init__.py":
            if any(isinstance(n, MUTABLE) for n in ast.walk(node.value)):
                say(file, node, "keep this in an object. Only fixed values can be outside one")


def check_used(name, trees):
    """What is public is there because something else needs it."""
    place, _, folder = name.partition(".")
    init = PLACES[place] / folder / "__init__.py"
    exports = {a.asname or a.name: n for n in trees[init].body if isinstance(n, ast.ImportFrom) for a in n.names} if init in trees else {}
    used = set().union(*(imported(t) for f, t in trees.items() if package(f) != name))
    for export, node in exports.items():
        if (name, export) not in used:
            say(init, node, f"nothing outside uses {export}, so do not export it")
    for file in [f for f in trees if package(f) == name]:
        others = {n.attr for f, t in trees.items() if f != file for n in ast.walk(t) if isinstance(n, ast.Attribute)}
        for c in [c for c in trees[file].body if isinstance(c, ast.ClassDef) and c.name in exports]:
            members: dict[str, ast.AST] = {m.name: m for m in c.body if isinstance(m, ast.FunctionDef)}
            members |= {n.attr: n for n in ast.walk(c) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and getattr(n.value, "id", "") == "self"}
            for m, member in members.items():
                if m[0] != "_" and m not in others:
                    say(file, member, f"no other file uses {c.name}.{m}, so start its name with _")


def check_test(file, tree):
    """The ways into the core that the tools do not see."""
    for node in ast.walk(tree):
        if getattr(node, "arg", None) in FIXTURES:
            say(file, node, "no mocks of internals. Pass a fake in through the public API")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search(r"\b(import|from) (server|chat|repair)\b", node.value):
            say(file, node, "code in a text reaches into the core. Test it from outside")


def git(*args):
    """The names of files that git gives."""
    r = subprocess.run(["git", "-c", f"safe.directory={ROOT}", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.split("\0")[:-1]


def check_changes():
    """What is not in main yet, committed or not, comes with a new file that says what it is."""
    for file in sorted((ROOT / NOTES).iterdir()):
        if not re.fullmatch(r"\d{4}-\d\d-\d\d-[a-z0-9-]+\.md", file.name):
            say(file, 1, "name it like 2026-12-29-what-it-is.md")
        if not re.fullmatch(NOTE, file.read_text()):
            say(file, 1, "the first line must be added, changed, fixed, removed or internal, then a colon and what it is. More can follow after an empty line")
    try:
        new = git("ls-files", "-z", "--others", "--exclude-standard")
        changed = [*git("diff", "-z", "--name-only", "--merge-base", MAIN), *new]
        notes = [*git("diff", "-z", "--name-only", "--merge-base", "--diff-filter=A", MAIN, "--", NOTES), *(f for f in new if f.startswith(f"{NOTES}/"))]
    except (OSError, subprocess.CalledProcessError) as e:
        wrong.append(f"git cannot say what is not in {MAIN} yet: {getattr(e, 'stderr', '') or e}")
        return
    if changed and not notes:
        wrong.append(f"{NOTES}: add a file that says what this changes. AGENTS.md says how")


def main():
    check_changes()
    if sys.argv[1:] != ["changes"]:
        check_code()
    print("\n".join(wrong) or "the rules are kept")
    sys.exit(bool(wrong))


def check_code():
    for tool, args in [*TOOLS.items(), *GO.items()]:
        try:
            r = subprocess.run([tool, *args], cwd=ROOT if tool in TOOLS else ROOT / "secrets", env={**os.environ, "PYTHONPATH": f"{CORE}:{CHAT}"}, capture_output=True, text=True, check=False)
        except FileNotFoundError:
            sys.exit(f"{tool} is not here. Use: ./dev check")
        if r.returncode or (tool == "gofmt" and r.stdout):
            wrong.append(f"{tool}:\n{(r.stdout + r.stderr).strip()}\n")

    files = [f for f in sorted({*ROOT.rglob("*.py"), *CONNECTS}) if not any(p[0] == "." for p in f.relative_to(ROOT).parts)]
    trees = {f: ast.parse(f.read_text(), str(f)) for f in files}
    for file, tree in trees.items():
        if package(file):
            check_given(file, tree)
        elif CORE in file.parents and file not in (*CONNECTS, *(p / "__init__.py" for p in PLACES.values())):
            say(file, 1, "put this in a package")
        elif file.name.startswith("test") or file.parent.name == "tests":
            check_test(file, tree)
    for name in sorted({package(f) for f in files} - {None}):
        check_used(name, trees)
    for file in sorted(f for f in (CORE / "built-in" / "apps").rglob("*") if f.suffix in (".html", ".js")):
        for number, line in enumerate(file.read_text().splitlines(), 1):
            if re.search(PAGE_ONLY, line):
                say(file, number, "the views that ship use only novum.js")


if __name__ == "__main__":
    main()
