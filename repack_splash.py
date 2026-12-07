import pathlib
import struct
import zlib
from PyInstaller.archive.readers import CArchiveReader
from PyInstaller.archive.writers import CArchiveWriter

PATCH_DIR = pathlib.Path(r"C:\Users\woe1\.gemini\antigravity\brain\69d99b74-398f-4361-a62c-10dc1b1d334d\scratch\splash_patch")
EXE_IN = pathlib.Path(r"C:\Users\woe1\.gemini\antigravity\scratch\VeloxCore_v2.1.exe")
EXE_OUT = PATCH_DIR / "VeloxCore_v2.1_patched.exe"

# 1. Patch Splash-00.res with splash_v21.png
orig_res = (PATCH_DIR / "Splash-00.res").read_bytes()
new_png = (PATCH_DIR / "splash_v21.png").read_bytes()

HDR_FMT = "!32s 32s 32s 32s II II II I"
HDR_LEN = struct.calcsize(HDR_FMT)
hdr = list(struct.unpack_from(HDR_FMT, orig_res, 0))
# Fields: 0..3 names, 4=script_len, 5=script_off, 6=image_len, 7=image_off, 8=req_len, 9=req_off, 10=center_mode
img_off = hdr[7]
hdr[6] = len(new_png)
new_hdr = struct.pack(HDR_FMT, *hdr)
new_res = new_hdr + orig_res[HDR_LEN:img_off] + new_png
new_res_path = PATCH_DIR / "Splash-00.res.new"
new_res_path.write_bytes(new_res)
print(f"Patched Splash-00.res: {len(orig_res)} -> {len(new_res)} bytes (img_off={img_off}, new_png={len(new_png)})")

# 2. Extract exact PE bootloader prefix + repack CArchive PKG cleanly preserving all entries
r = CArchiveReader(str(EXE_IN))
pkg_start = r._start_offset
pkg_end = r._end_offset
print(f"Bootloader PE prefix: {pkg_start} bytes, pkg_end: {pkg_end}, TOC entries: {len(r.toc)}")

# Copy raw bootloader PE prefix
exe_bytes = EXE_IN.read_bytes()
bootloader = exe_bytes[:pkg_start]

# Build new PKG directly preserving compressed blobs for all untouched entries
# (100% lossless and fast: avoids re-compressing 55MB of unchanged files!)
raw_pkg_entries = []
toc_items = list(r.toc.items())
for name, (dpos, dlen, ulen, flag, typcd) in toc_items:
    if name == "Splash-00.res":
        comp = zlib.compress(new_res, level=9)
        raw_pkg_entries.append((name, comp, len(new_res), 1, typcd))
    else:
        abs_off = pkg_start + dpos
        raw_pkg_entries.append((name, exe_bytes[abs_off : abs_off + dlen], ulen, flag, typcd))

# Build PKG body + TOC + Cookie matching CArchiveWriter format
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
    # Entry length must be aligned to 16 bytes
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

# Read original cookie to preserve exact magic, pyvers, pylibname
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
ext_res = r2.extract("Splash-00.res")
assert ext_res == new_res, "Splash-00.res verification mismatch!"
assert len(r2.toc) == len(r.toc), "TOC entry count mismatch!"
print(f"VERIFIED OK! Patched EXE: {EXE_OUT} ({EXE_OUT.stat().st_size} bytes, {len(r2.toc)} TOC entries)")
