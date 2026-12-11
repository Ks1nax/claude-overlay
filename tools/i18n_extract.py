# -*- coding: utf-8 -*-
"""Собрать все показываемые тексты программы → app/locales/{uk,en}.json (новые — с пустым переводом).
Запуск: python tools/i18n_extract.py   (--check: только сказать, чего не хватает)

Берутся русские строки из app/*.py и окна (app/web/*.js, *.html); f-строки — шаблоном с «{}».
Не берутся: описания функций, сообщения в журнал (print), сравнения и разбор голосовых команд, инструкции Claude."""

import ast
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCALES = os.path.join(ROOT, "app", "locales")
CYR = re.compile("[А-Яа-яЁёІіЇїЄєҐґ]")
SKIP_FILES = {"prompts.py", "textfmt.py", "i18n.py", "__init__.py"}
SKIP_FUNCS = {"command", "is_login_error", "split_wake", "is_junk", "_options", "answer_language_rule"}
SKIP_CALLS = {"print", "compile", "search", "match", "sub", "findall", "split", "startswith", "endswith", "replace",
              "strip", "lstrip", "rstrip", "lower", "upper", "encode", "get", "setdefault", "getattr", "hasattr"}
LANGS = ("uk", "en")


def clean(s):
    s = re.sub(r"\{[^{}\s]*\}", "{}", s.strip())     # «{:.0f} пикс.», «{name}» → «{} пикс.»: так текст выглядит после подстановки
    return s if CYR.search(s) else ""


def py_strings(path):
    src = io.open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                docs.add(id(body[0].value))
    out = set()

    def visit(node, skip=False):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in SKIP_FUNCS:
            return
        if isinstance(node, ast.Compare):
            skip = True
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if name in SKIP_CALLS:
                for a in node.args:            # print(...) и разбор строк — не показываются
                    visit(a, True)
                for k in node.keywords:
                    visit(k.value, True)
                visit(f, skip)
                return
        if isinstance(node, ast.JoinedStr):
            if not skip:
                parts = []
                for v in node.values:
                    parts.append(v.value if isinstance(v, ast.Constant) else "{}")
                t = "".join(parts)
                if CYR.search(t):
                    for line in t.split("\n"):
                        if clean(line):
                            out.add(clean(line))
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if not skip and id(node) not in docs and CYR.search(node.value):
                for line in node.value.split("\n"):
                    if clean(line):
                        out.add(clean(line))
            return
        for child in ast.iter_child_nodes(node):
            visit(child, skip)

    visit(tree)
    return out


def web_strings(path):
    src = io.open(path, encoding="utf-8").read()
    out = set()
    lits = re.findall(r'`((?:[^`\\]|\\.)*)`|"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'', src)
    texts = [a or b or c for a, b, c in lits] if path.endswith(".js") else [src]
    for t in texts:
        if not CYR.search(t):
            continue
        t = re.sub(r"\$\{[^{}]*(\{[^{}]*\}[^{}]*)*\}", "{}", t)      # ${...} → {}
        for attr in re.findall(r'(?:data-tip|placeholder|title)="([^"]*)"', t):
            if clean(attr):
                out.add(clean(attr))
        for frag in re.split(r"<[^>]*>", t):
            frag = frag.replace("&nbsp;", " ")
            for piece in frag.split("\n"):
                if clean(piece) and "{}" != clean(piece):
                    out.add(clean(piece))
    return out


def collect():
    found = set()
    for name in sorted(os.listdir(os.path.join(ROOT, "app"))):
        if name.endswith(".py") and name not in SKIP_FILES:
            found |= py_strings(os.path.join(ROOT, "app", name))
    found |= py_strings(os.path.join(ROOT, "overlay.py"))
    for name in ("app.js", "index.html"):
        found |= web_strings(os.path.join(ROOT, "app", "web", name))
    # шаблоны, состоящие только из «{}» и знаков, переводить нечего
    return sorted(s for s in found if CYR.search(s.replace("{}", "")))


def main():
    strings = collect()
    os.makedirs(LOCALES, exist_ok=True)
    missing = {}
    for code in LANGS:
        path = os.path.join(LOCALES, code + ".json")
        try:
            cur = json.load(io.open(path, encoding="utf-8"))
        except (OSError, ValueError):
            cur = {}
        missing[code] = [s for s in strings if not cur.get(s)]
        if "--check" not in sys.argv:
            merged = {s: cur.get(s, "") for s in strings}
            json.dump(merged, io.open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
    print(f"текстов: {len(strings)}; без перевода: " + ", ".join(f"{c} — {len(m)}" for c, m in missing.items()))
    return 1 if any(missing.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
