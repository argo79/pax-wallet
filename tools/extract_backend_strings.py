#!/usr/bin/env python3
"""tools/extract_backend_strings.py

R5b: estrae le stringhe utente di `wallet_backend.py` in chiavi i18n
(`backend.<sezione>.<slug>`) dentro `translations/it.json` e `translations/en.json`,
e sostituisce le stringhe con `self.t(...)`.

Gestisce:
- chiamate print/print_* con primo argomento stringa
- campi dict "message" / "error" / "details" con valore stringa/f-string
Le righe complesse (es. espressioni condizionali) sono segnalate nel report.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WB_PATH = ROOT / "wallet_backend.py"
REPORT_PATH = ROOT / "tools" / "_backend_strings_report.txt"

PRINT_RE = re.compile(
    r'(?P<func>print(?:_green|_yellow|_red|_blue|_cyan|_bold)?)'
    r'\(\s*(?P<f>f?)(?P<q>["\'])(?P<text>.*?)(?P=q)(?=\s*[),])'
)
FIELD_RE = re.compile(
    r'(?P<field>"(?:message|error|details)"\s*:\s*)'
    r'(?P<f>f?)(?P<q>["\'])(?P<text>.*?)(?P=q)(?=\s*[,}#]|$)'
)
PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")
DEF_RE = re.compile(r"^    def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
FIELD_HINT_RE = re.compile(r'"(?:message|error|details)"\s*:')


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


def translate_pair(it_text, en_text, is_fstring):
    if not is_fstring:
        return it_text, en_text, []
    it_ph = placeholders(it_text)
    en_ph = placeholders(en_text)
    if len(it_ph) != len(en_ph):
        return None
    used, names = set(), []
    for idx, (_full, expr, _spec) in enumerate(it_ph):
        name = expr if IDENT_RE.match(expr) else f"arg{idx + 1}"
        base, n = name, 2
        while name in used:
            name = f"{base}_{n}"
            n += 1
        used.add(name)
        names.append(name)
    it_tpl = rebuild_template(it_text, it_ph, names)
    en_tpl = rebuild_template(en_text, en_ph, names)
    if it_tpl is None or en_tpl is None:
        return None
    args = [f"{name}={expr}" for name, (_full, expr, _spec) in zip(names, it_ph)]
    return it_tpl, en_tpl, args


def main():
    lines = WB_PATH.read_text(encoding="utf-8").splitlines()
    backend_it, backend_en = {}, {}
    seen = {}
    report = []
    out_lines = []
    section, transformed = "cli", 0
    in_wallet_backend = False
    nested_class_indent = None

    def register(text, is_f, sec):
        res = translate_pair(text, text, is_f)
        if res is None:
            return None
        it_tpl, en_tpl, args = res
        if it_tpl in seen:
            return seen[it_tpl], args
        base = slugify(text)
        slug, n = base, 2
        while slug in backend_it.get(sec, {}):
            slug = f"{base}_{n}"
            n += 1
        key = f"backend.{sec}.{slug}"
        backend_it.setdefault(sec, {})[slug] = it_tpl
        backend_en.setdefault(sec, {})[slug] = en_tpl
        seen[it_tpl] = key
        return key, args

    for idx, line in enumerate(lines):
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())

        if line.startswith("class WalletBackend"):
            in_wallet_backend = True
        elif in_wallet_backend and re.match(r"^(class|def) ", line):
            in_wallet_backend = False

        # Gestione classi annidate (es. CliWrapper): non trasformare il loro interno
        if re.match(r"^\s+class\s+", line):
            nested_class_indent = indent
        elif nested_class_indent is not None and stripped and indent <= nested_class_indent:
            nested_class_indent = None

        m = DEF_RE.match(line)
        if m:
            section = m.group(1).lstrip("_") or "cli"

        if (
            not in_wallet_backend
            or nested_class_indent is not None
            or indent < 8
            or not stripped
            or stripped.startswith("#")
        ):
            out_lines.append(line)
            continue

        fm = FIELD_RE.search(line)
        if fm:
            reg = register(fm.group("text"), fm.group("f") == "f", section)
            if reg is None:
                report.append((idx + 1, line))
                out_lines.append(line)
                continue
            key, args = reg
            argstr = "".join(", " + a for a in args)
            out_lines.append(line[: fm.start("f")] + f'self.t("{key}"{argstr})' + line[fm.end():])
            transformed += 1
            continue

        pm = PRINT_RE.search(line)
        if pm:
            reg = register(pm.group("text"), pm.group("f") == "f", section)
            if reg is None:
                report.append((idx + 1, line))
                out_lines.append(line)
                continue
            key, args = reg
            argstr = "".join(", " + a for a in args)
            out_lines.append(line[: pm.start("f")] + f'self.t("{key}"{argstr})' + line[pm.end():])
            transformed += 1
            continue

        if FIELD_HINT_RE.search(line):
            report.append((idx + 1, line))
        out_lines.append(line)

    WB_PATH.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    for lang, data in (("it", backend_it), ("en", backend_en)):
        path = ROOT / "translations" / f"{lang}.json"
        existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        existing.setdefault("backend", {})
        for sec, entries in data.items():
            existing["backend"].setdefault(sec, {})
            existing["backend"][sec].update(entries)
        path.write_text(
            json.dumps(existing, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    keys_count = sum(len(v) for v in backend_it.values())
    out = [f"Trasformate: {transformed}", f"Chiavi backend: {keys_count}", f"Da rifinire: {len(report)}", ""]
    for line_no, text in report:
        out.append(f"L{line_no}: {text.strip()}")
    REPORT_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out[:3]))
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()

