import marshal
import pathlib
import struct
import zlib
from PyInstaller.archive.readers import CArchiveReader

PATCH_DIR = pathlib.Path(r"C:\Users\woe1\.gemini\antigravity\brain\69d99b74-398f-4361-a62c-10dc1b1d334d\scratch\splash_patch")
EXT_PY = pathlib.Path(r"C:\Users\woe1\.gemini\antigravity\scratch\VeloxCore_v21_AI_Extension.py")
EXE_IN = pathlib.Path(r"C:\Users\woe1\.gemini\antigravity\scratch\VeloxCore_v2.1.exe")
EXE_OUT = PATCH_DIR / "VeloxCore_v2.1_ai_enhanced.exe"

# 1. Compile extension to Python 3.12 marshal bytecode (exact PyInstaller 's' entry format)
src = EXT_PY.read_text(encoding="utf-8")
code_obj = compile(src, "pyi_rth_velox_ai_v21.py", "exec")
marshaled = marshal.dumps(code_obj)
compressed_hook = zlib.compress(marshaled, level=9)
print(f"Compiled pyi_rth_velox_ai_v21: {len(marshaled)} raw -> {len(compressed_hook)} compressed bytes")

# 2. Read existing CArchive & inject pyi_rth_velox_ai_v21 right before ArcRaiders_Optimizer
r = CArchiveReader(str(EXE_IN))
pkg_start = r._start_offset
pkg_end = r._end_offset
exe_bytes = EXE_IN.read_bytes()
bootloader = exe_bytes[:pkg_start]

raw_pkg_entries = []
inserted = False
for name, (dpos, dlen, ulen, flag, typcd) in r.toc.items():
    if name == "pyi_rth_velox_ai_v21":
        continue  # Replace if already present
    if name == "ArcRaiders_Optimizer" and not inserted:
        raw_pkg_entries.append(("pyi_rth_velox_ai_v21", compressed_hook, len(marshaled), 1, "s"))
        inserted = True
    abs_off = pkg_start + dpos
    raw_pkg_entries.append((name, exe_bytes[abs_off : abs_off + dlen], ulen, flag, typcd))

assert inserted, "ArcRaiders_Optimizer entry not found!"

ENTRY_FMT = "!iiiiBB"
ENTRY_SIZE = struct.calcsize(ENTRY_FMT)
COOKIE_FMT = "!8siiii64s"
COOKIE_SIZE = struct.calcsize(COOKIE_FMT)

body_parts = []
toc_parts = []
cur_pos = 0
for name, blob, ulen, flag, typcd in raw_pkg_entries:
    dlen = len(blob)
    body_parts.append(blob)
    name_b = name.encode("utf-8")
    raw_len = ENTRY_SIZE + len(name_b) + 1
    padded_len = (raw_len + 15) & ~15
    pad_zeros = b"\x00" * (padded_len - ENTRY_SIZE - len(name_b))
    typ_b = typcd.encode("ascii")[0] if isinstance(typcd, str) else typcd
    toc_parts.append(struct.pack(ENTRY_FMT, padded_len, cur_pos, dlen, ulen, flag, typ_b) + name_b + pad_zeros)
    cur_pos += dlen

toc_bytes = b"".join(toc_parts)
toc_pos = cur_pos
toc_len = len(toc_bytes)
total_pkg_len = toc_pos + toc_len + COOKIE_SIZE

orig_cookie_off = pkg_end - COOKIE_SIZE
magic, _old_len, _old_toc, _old_toclen, pyvers, pylibname = struct.unpack_from(COOKIE_FMT, exe_bytes, orig_cookie_off)
new_cookie = struct.pack(COOKIE_FMT, magic, total_pkg_len, toc_pos, toc_len, pyvers, pylibname)

with open(EXE_OUT, "wb") as fp:
    fp.write(bootloader)
    for part in body_parts:
        fp.write(part)
    fp.write(toc_bytes)
    fp.write(new_cookie)

# 3. Verify patched EXE with CArchiveReader!
r2 = CArchiveReader(str(EXE_OUT))
assert "pyi_rth_velox_ai_v21" in r2.toc, "Hook missing from TOC!"
ext_hook = r2.extract("pyi_rth_velox_ai_v21")
assert ext_hook == marshaled, "Hook bytecode verification mismatch!"
print(f"VERIFIED OK! {EXE_OUT.name} ({EXE_OUT.stat().st_size} bytes, {len(r2.toc)} TOC entries)")
