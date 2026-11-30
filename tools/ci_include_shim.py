#!/usr/bin/env python3
"""Create build/inc_ci, a fallback include directory that fixes filename case.

The sources were written on Windows, where #include "ddini.h" finds Ddini.h. On Linux
(GitHub Actions) the file system is case-sensitive and every translation unit fails.

For each #include spelling found in src/ whose exact name does not exist in the include
directories, this script adds a symlink with the REQUESTED spelling that points to the real
header (matched case-insensitively by file name). build/flags.sh adds the directory with
-idirafter, so it is only a last-resort fallback and never overrides a real header.

Usage (from anywhere):  python3 tools/ci_include_shim.py
"""
import os
import re
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")
OUT = os.path.join(ROOT, "build", "inc_ci")

# Same directories as the include paths used by build/flags.sh and build/build_dmcr.sh
SEARCH = [
    "platform",
    "MainExe",
    "MainExe/Arc",
    "MainExe/NewCode",
    "MainExe/HTTP",
    "CommCore",
    "IChat",
    "IChat/Chat",
    "IntExplorer",
]
HDR_EXT = (".h", ".hpp", ".hh", ".inc", ".inl", ".def")
SRC_EXT = (".c", ".cpp", ".cc", ".h", ".hpp", ".hh", ".inc", ".inl")

# lowercase file name -> real path (first directory in SEARCH wins, like -I order)
index = {}
for rel in SEARCH:
    d = os.path.join(SRC, rel)
    if not os.path.isdir(d):
        continue
    for name in sorted(os.listdir(d)):
        path = os.path.join(d, name)
        if os.path.isfile(path) and name.lower().endswith(HDR_EXT):
            index.setdefault(name.lower(), path)

inc_re = re.compile(r'^\s*#\s*include\s*["<]([^">]+)[">]', re.M)
tokens = set()
for dirpath, _dirs, files in os.walk(SRC):
    for f in files:
        if not f.lower().endswith(SRC_EXT):
            continue
        try:
            with open(os.path.join(dirpath, f), encoding="latin-1") as fh:
                text = fh.read()
        except OSError:
            continue
        tokens.update(m.group(1).strip() for m in inc_re.finditer(text))

if os.path.isdir(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)

def find_case_insensitive(rel):
    """Resolve rel ('CEngine/goaceng.h') under each search dir, ignoring case of every part."""
    parts = rel.split("/")
    for base in SEARCH:
        cur = os.path.join(SRC, base)
        ok = os.path.isdir(cur)
        for i, part in enumerate(parts):
            if not ok:
                break
            try:
                names = os.listdir(cur)
            except OSError:
                ok = False
                break
            hit = next((n for n in names if n.lower() == part.lower()), None)
            if hit is None:
                ok = False
                break
            cur = os.path.join(cur, hit)
        if ok and os.path.isfile(cur):
            return cur
    return None


made = 0
for tok in sorted(tokens):
    norm = tok.replace("\\", "/")
    real = index.get(os.path.basename(norm).lower()) if "/" not in norm else find_case_insensitive(norm)
    if not real:
        real = find_case_insensitive(norm)
    if not real:
        continue  # system header (<sys/socket.h>, <Math.h> is handled below) or not in the repo
    if any(os.path.exists(os.path.join(SRC, s, norm)) for s in SEARCH):
        continue  # the exact spelling already resolves
    # normalized spelling, plus the literal spelling for includes that use backslashes
    for spelling in {norm, tok}:
        dest = os.path.join(OUT, spelling)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not os.path.lexists(dest):
            os.symlink(real, dest)
            made += 1

# Windows spells some SYSTEM headers with a capital letter (Math.h). Point them at the real one.
for name, target in (("Math.h", "math.h"), ("String.h", "string.h"), ("Stdio.h", "stdio.h"),
                     ("Stdlib.h", "stdlib.h"), ("Time.h", "time.h"), ("Ctype.h", "ctype.h")):
    if name in tokens:
        dest = os.path.join(OUT, name)
        if not os.path.lexists(dest):
            with open(dest, "w") as fh:
                fh.write("#include <%s>\n" % target)
            made += 1

# ---------------------------------------------------------------------------------------------
# Second pass: IntExplorer has its OWN Bmptool.h (with PAL3/PAL4) next to MainExe/Bmptool.h.
# On Windows, #include "bmptool.h" from an IntExplorer file finds IntExplorer/Bmptool.h first
# (the includer's directory and -I IntExplorer win, case does not matter). On Linux the symlink
# above would point at MainExe/Bmptool.h, which is the wrong one. So IntExplorer gets its own
# fallback directory, built with IntExplorer searched FIRST. build_dmcr.sh adds it with -I before
# -I MainExe, only when the directory exists.
# ---------------------------------------------------------------------------------------------
OUT_IE = os.path.join(ROOT, "build", "inc_ci_ie")
IE_SEARCH = ["IntExplorer"] + SEARCH
ie_index = {}
for rel in IE_SEARCH:
    d = os.path.join(SRC, rel)
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            path = os.path.join(d, name)
            if os.path.isfile(path) and name.lower().endswith(HDR_EXT):
                ie_index.setdefault(name.lower(), path)

ie_tokens = set()
ie_dir = os.path.join(SRC, "IntExplorer")
for f in os.listdir(ie_dir):
    if f.lower().endswith(SRC_EXT):
        try:
            with open(os.path.join(ie_dir, f), encoding="latin-1") as fh:
                ie_tokens.update(m.group(1).strip() for m in inc_re.finditer(fh.read()))
        except OSError:
            pass

if os.path.isdir(OUT_IE):
    shutil.rmtree(OUT_IE)
os.makedirs(OUT_IE)
made_ie = 0
for tok in sorted(ie_tokens):
    norm = tok.replace("\\", "/")
    if "/" in norm:
        continue  # path-style includes are handled by the first pass
    real = ie_index.get(norm.lower())
    if not real:
        continue
    # an exact-case match found in IntExplorer itself needs no link
    if os.path.exists(os.path.join(ie_dir, norm)):
        continue
    dest = os.path.join(OUT_IE, norm)
    if not os.path.lexists(dest):
        os.symlink(real, dest)
        made_ie += 1
print("ci_include_shim: %d IntExplorer-first links created in %s" % (made_ie, OUT_IE))

print("ci_include_shim: %d include spellings scanned, %d links created in %s" % (len(tokens), made, OUT))
