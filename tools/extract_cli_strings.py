#!/usr/bin/env python3
"""tools/extract_cli_strings.py

Bootstrap R5: unifica le CLI IT/EN in `wallet_cli.py` con chiavi i18n.

- Legge `wallet_frontend.py` (IT) e `wallet_en_cli.py` (EN), allineati riga-per-riga.
- Per ogni riga che differisce, sostituisce le stringhe utente passate a
  print/print_* / input / getpass.getpass con `self.t("sezione.slug", ...)`.
- Genera `locale/it.json` e `locale/en.json` (JSON annidato, facilmente espandibile).
- Scrive `wallet_cli.py` (logica IT + i18n). Le righe complesse sono segnalate.

Uso: ./venv/bin/python tools/extract_cli_strings.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IT_PATH = ROOT / "wallet_frontend.py"
EN_PATH = ROOT / "wallet_en_cli.py"
OUT_PATH = ROOT / "wallet_cli.py"
LOCALE_DIR = ROOT / "translations"
REPORT_PATH = ROOT / "tools" / "_extraction_report.txt"

CALL_RE = re.compile(
    r'(?P<func>print(?:_green|_yellow|_red|_blue|_cyan|_bold)?|input|getpass\.getpass)'
    r'\(\s*(?P<f>f?)(?P<q>["\'])(?P<text>.*?)(?P=q)(?=\s*[),])'
)
PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")
DEF_RE = re.compile(r"^    def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CALL_HINT_RE = re.compile(r"\b(print|input|getpass)\w*\(")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:40] or "msg"


def split_expr_spec(inner: str):
    """Divide 'expr:spec' o 'expr!r' al livello top-level (fuori da quote/parentesi)."""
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
    it_lines = IT_PATH.read_text(encoding="utf-8").splitlines()
    en_lines = EN_PATH.read_text(encoding="utf-8").splitlines()
    if len(it_lines) < 200 or len(en_lines) < 200:
        print(
            "⚠️ Bootstrap già eseguito: wallet_frontend.py / wallet_en_cli.py sono ora "
            "wrapper. Modifica direttamente wallet_cli.py e translations/*.json."
        )
        return
    if len(it_lines) != len(en_lines):
        print(f"⚠️ righe diverse: IT={len(it_lines)} EN={len(en_lines)}")

    it_data, en_data = {}, {}
    out_lines, report = [], []
    section, transformed = "cli", 0

    for idx, it_line in enumerate(it_lines):
        en_line = en_lines[idx] if idx < len(en_lines) else it_line

        m = DEF_RE.match(it_line)
        if m:
            section = m.group(1).lstrip("_") or "cli"

        if it_line == en_line:
            out_lines.append(it_line)
            continue

        stripped = it_line.strip()
        if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
            out_lines.append(it_line)
            continue

        cm = CALL_RE.search(it_line)
        en_cm = CALL_RE.search(en_line)
        if not cm or not en_cm:
            if CALL_HINT_RE.search(it_line):
                report.append((idx + 1, it_line, en_line))
            out_lines.append(it_line)
            continue

        is_fstring = cm.group("f") == "f"
        result = translate_pair(cm.group("text"), en_cm.group("text"), is_fstring)
        if result is None:
            report.append((idx + 1, it_line, en_line))
            out_lines.append(it_line)
            continue

        it_tpl, en_tpl, args = result
        base = slugify(cm.group("text"))
        slug, n = base, 2
        while slug in it_data.get(section, {}):
            slug = f"{base}_{n}"
            n += 1
        key = f"{section}.{slug}"
        it_data.setdefault(section, {})[slug] = it_tpl
        en_data.setdefault(section, {})[slug] = en_tpl

        argstr = "".join(", " + a for a in args)
        new_literal = f'self.t("{key}"{argstr})'
        new_line = it_line[: cm.start("f")] + new_literal + it_line[cm.end():]
        out_lines.append(new_line)
        transformed += 1

    text = "\n".join(out_lines) + "\n"
    for line in list(text.splitlines()):
        if line.startswith("from wallet_backend import"):
            text = text.replace(line, line + "\nfrom i18n import N_", 1)
            break
    text = text.replace(
        "    def __init__(self):\n",
        "    def __init__(self, lang: Optional[str] = None):\n"
        "        self.i18n = N_(lang)\n"
        "        self.t = self.i18n.t\n",
        1,
    )
    text = text.replace(
        "    cli = PaxWalletCLI()\n    cli.run()",
        "    import argparse\n"
        '    parser = argparse.ArgumentParser(description="PAX Wallet CLI")\n'
        '    parser.add_argument("--lang", default=None, help="Lingua: it, en")\n'
        "    args, _ = parser.parse_known_args()\n"
        "    cli = PaxWalletCLI(lang=args.lang)\n"
        "    cli.run()",
        1,
    )

    OUT_PATH.write_text(text, encoding="utf-8")
    LOCALE_DIR.mkdir(exist_ok=True)
    (LOCALE_DIR / "it.json").write_text(
        json.dumps(it_data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (LOCALE_DIR / "en.json").write_text(
        json.dumps(en_data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    lines = [f"Trasformate: {transformed}", f"Da rifinire: {len(report)}", ""]
    for line_no, it_line, en_line in report:
        lines.append(f"L{line_no}")
        lines.append(f"  IT: {it_line.strip()}")
        lines.append(f"  EN: {en_line.strip()}")
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines[:2]))
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()

