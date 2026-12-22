"""Verifie qu'aucune sequence mojibake (UTF-8 lu comme cp1252) ne subsiste."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCLUDE_DIRS = {".venv", "node_modules", ".git", "__pycache__", "dist", "build", ".pytest_cache"}
# Sequences mojibake : "é" mal décodé = C3 A9 lu comme é, etc.
BAD = [
    "\u00c3\u00a9", "\u00c3\u00a8", "\u00c3\u00b4", "\u00c3\u00a7",
    "\u00c3\u00aa", "\u00c3\u00a0", "\u00c3\u00ae", "\u00c3\u00bb",
    "\u00c3\u0089", "\u00c3\u0088", "\u00c3\u0094", "\u00c3\u0087",
    "\u00e2\u20ac\u2122", "\u00e2\u20ac\u201c", "\u00c2\u00ab", "\u00c2\u00bb",
]

count = 0
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
    for name in filenames:
        path = os.path.join(dirpath, name)
        ext = os.path.splitext(name)[1].lower()
        if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".exe", ".dll", ".pyc", ".woff2", ".ttf"}:
            continue
        try:
            raw = open(path, "rb").read()
        except OSError:
            continue
        if b"\x00" in raw:
            continue
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            print("NON-UTF8 :", os.path.relpath(path, ROOT))
            continue
        found = [b for b in BAD if b in text]
        if found:
            count += 1
            print("MOJIBAKE :", os.path.relpath(path, ROOT), "->", len(found), "sequences")

print()
print("Fichiers avec mojibake restant :", count)
