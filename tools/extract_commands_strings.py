#!/usr/bin/env python3
"""tools/extract_commands_strings.py

R5c: estrae le stringhe utente di `commands/xlm_commands.py` in chiavi i18n
(`commands.xlm.<sezione>.<slug>`) e le sostituisce con `_t(...)`.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "commands" / "xlm_commands.py"
REPORT_PATH = ROOT / "tools" / "_commands_strings_report.txt"

PRINT_RE = re.compile(
    r'(?P<func>print)\(\s*(?P<f>f?)(?P<q>["\'])(?P<text>.*?)(?P=q)(?=\s*[),])'
)
PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")
DEF_RE = re.compile(r"^def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:40] or "msg"


def split_expr_spec(inner: str):
    depth, quote = 0, None
    for i, ch in enumerate(inner):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch in ":!" and depth == 0:
            return inner[:i], inner[i:]
    return inner, ""


def placeholders(text: str):
    out = []
    for m in PLACEHOLDER_RE.finditer(text):
        expr, spec = split_expr_spec(m.group(1))
        out.append((m.group(0), expr.strip(), spec))
    return out


def rebuild_template(text: str, phs, names):
    out, last = [], 0
    for (full, _expr, spec), name in zip(phs, names):
        start = text.find(full, last)
        if start < 0:
            return None
        out.append(text[last:start])
        out.append("{" + name + spec + "}")
        last = start + len(full)
    out.append(text[last:])
    return "".join(out)


def translate_pair(text, is_fstring):
    if not is_fstring:
        return text, []
    phs = placeholders(text)
    used, names = set(), []
    for idx, (_full, expr, _spec) in enumerate(phs):
        name = expr if IDENT_RE.match(expr) else f"arg{idx + 1}"
        base, n = name, 2
        while name in used:
            name = f"{base}_{n}"
            n += 1
        used.add(name)
        names.append(name)
    tpl = rebuild_template(text, phs, names)
    if tpl is None:
        return None
    args = [f"{name}={expr}" for name, (_full, expr, _spec) in zip(names, phs)]
    return tpl, args


def main():
    lines = TARGET.read_text(encoding="utf-8").splitlines()
    data_it, data_en, seen = {}, {}, {}
    out_lines, report = [], []
    section, transformed = "commands", 0

    for line in lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        m = DEF_RE.match(line)
        if m:
            section = m.group(1).lstrip("_") or "commands"
        if indent < 4 or not stripped or stripped.startswith("#"):
            out_lines.append(line)
            continue

        pm = PRINT_RE.search(line)
        if not pm:
            out_lines.append(line)
            continue

        is_f = pm.group("f") == "f"
        res = translate_pair(pm.group("text"), is_f)
        if res is None:
            report.append(line)
            out_lines.append(line)
            continue
        tpl, args = res
        if tpl in seen:
            key = seen[tpl]
        else:
            base = slugify(pm.group("text"))
            slug, n = base, 2
            while slug in data_it.get(section, {}):
                slug = f"{base}_{n}"
                n += 1
            key = f"commands.xlm.{section}.{slug}"
            data_it.setdefault(section, {})[slug] = tpl
            data_en.setdefault(section, {})[slug] = tpl
            seen[tpl] = key
        argstr = "".join(", " + a for a in args)
        out_lines.append(line[: pm.start("f")] + f'_t("{key}"{argstr})' + line[pm.end():])
        transformed += 1

    text = "\n".join(out_lines) + "\n"
    if "def _t(" not in text:
        anchor = "logger = logging.getLogger(__name__)"
        inject = (
            "from i18n import N_\n\n\n"
            "def _t(key: str, **params) -> str:\n"
            "    \"\"\"Traduzione lazy (rispetta PAX_WALLET_LANG a runtime).\"\"\"\n"
            "    return N_().t(key, **params)"
        )
        text = text.replace(anchor, anchor + "\n\n" + inject, 1)
    TARGET.write_text(text, encoding="utf-8")

    for lang, data in (("it", data_it), ("en", data_en)):
        path = ROOT / "translations" / f"{lang}.json"
        existing = json.loads(path.read_text(encoding="utf-8"))
        existing.setdefault("commands", {}).setdefault("xlm", {})
        for sec, entries in data.items():
            existing["commands"]["xlm"].setdefault(sec, {}).update(entries)
        path.write_text(
            json.dumps(existing, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    keys = sum(len(v) for v in data_it.values())
    out = [f"Trasformate: {transformed}", f"Chiavi commands.xlm: {keys}", f"Da rifinire: {len(report)}"]
    out += [f"  {r.strip()}" for r in report]
    REPORT_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out[:3]))
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
