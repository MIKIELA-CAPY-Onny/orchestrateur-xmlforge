"""Repare le mojibake (UTF-8 lu comme latin-1/cp1252) dans les fichiers texte du projet."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCLUDE_DIRS = {".venv", "node_modules", ".git", "__pycache__", "dist", "build", ".pytest_cache", "xml", "sql"}
TEXT_EXT = {".py", ".html", ".js", ".ts", ".css", ".json", ".md", ".xml", ".yaml", ".yml", ".csv", ".env", ".mjs", ".txt", ".toml", ".cfg", ".ini", ""}

# Sequences mojibake typiques -> caractere d'origine (latin-1/cp1252 vers UTF-8)
MOJIBAKE_MAP = {
    "é": "é", "è": "è", "ê": "ê", "à": "à", "â": "â", "î": "î",
    "ï": "ï", "ô": "ô", "ö": "ö", "û": "û", "ù": "ù", "ü": "ü",
    "ç": "ç", "É": "É", "È": "È", "Ê": "Ê", "À": "À", "": "",
    "Î": "Î", "Ù": "Ù", "Û": "Û", "Ç": "Ç", "'": "'", "'": "'",
    "“": "\u201c", "â€\x9d": "\u201d", "–": "–", "—": "—",
    "…": "…", "«": "«", "»": "»", "°": "°", "²": "²", "³": "³",
    "µ": "µ", "": "", "œ": "œ", "Œ": "Œ", "ë": "ë", "ä": "ä",
    "Å": "Å", "Ñ": "Ñ", "ó": "ó", "ú": "ú", "í": "í",
}


def fix_text(text: str) -> tuple[str, bool]:
    """Remplace les sequences mojibake connues. Retourne (texte, modifie)."""
    out = text
    for bad, good in MOJIBAKE_MAP.items():
        if bad in out:
            out = out.replace(bad, good)
    return out, out != text


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for name in filenames:
            path = os.path.join(dirpath, name)
            ext = os.path.splitext(name)[1].lower()
            if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".exe", ".dll", ".pyc", ".woff2", ".ttf"}:
                continue
            yield path


def main() -> int:
    fixed_files: list[str] = []
    for path in iter_files():
        try:
            raw = open(path, "rb").read()
        except OSError:
            continue
        if b"\x00" in raw:
            continue  # binaire
        # Fichiers .env : ignorés car secrets/pas d'accents
        if path.endswith(".env"):
            continue
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        had_bom = raw.startswith(b"\xef\xbb\xbf")
        new_text, changed = fix_text(text)
        if changed or had_bom:
            if had_bom:
                # retire le BOM
                pass
            open(path, "w", encoding="utf-8", newline="").write(new_text)
            fixed_files.append(os.path.relpath(path, ROOT))
    print(f"{len(fixed_files)} fichier(s) corrige(s) :")
    for f in fixed_files:
        print("  -", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
