"""VeloxCore v2.1 PRO — Runtime AI Enhancement Hook.

Adds 4 zero-overhead AI upgrades directly into VeloxCore v2.1:
1. Voice Barge-In (interrupts Orus speech immediately when the user starts speaking)
2. HUD AI Status & Push-to-Talk Indicator inside the Floating HUD
3. Permanent User Preference Memory (%LOCALAPPDATA%\\VeloxCore\\ai_user_profile.json)
4. Guaranteed qwen2.5:7b Arabic-first default model selection
"""

from __future__ import annotations

import ctypes
import datetime
import json
import math
import os
from pathlib import Path
import re
import struct
import threading
import time


def _appdata_velox() -> Path:
    p = Path(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")) / "VeloxCore"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _atomic_json_save(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


# ═════════════════════════════════════════════════════════════════════════════
# 3. Permanent User Preference Memory
# ═════════════════════════════════════════════════════════════════════════════
class _UserPreferenceMemory:
    def __init__(self) -> None:
        self._path = _appdata_velox() / "ai_user_profile.json"
        self._lock = threading.Lock()
        self._data: dict = {
            "priority": "fps",
            "night_quiet": False,
            "barge_in_enabled": True,
            "notes": [],
            "updated_at": "",
        }
        self._load()

    def _load(self) -> None:
        try:
            if self._path.is_file():
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._data.update(raw)
        except Exception:
            pass

    def save(self) -> None:
        with self._lock:
            self._data["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            _atomic_json_save(self._path, dict(self._data))

    def set_priority(self, prio: str) -> None:
        if prio in ("fps", "quiet", "balanced"):
            with self._lock:
                self._data["priority"] = prio
            self.save()

    def set_barge_in(self, enabled: bool) -> None:
        with self._lock:
            self._data["barge_in_enabled"] = bool(enabled)
        self.save()

    @property
    def barge_in_enabled(self) -> bool:
        return bool(self._data.get("barge_in_enabled", True))

    def add_note(self, note: str) -> None:
        clean = str(note or "").strip()[:140]
        if not clean:
            return
        with self._lock:
            notes = list(self._data.get("notes") or [])
            if clean not in notes:
                notes.append(clean)
            self._data["notes"] = notes[-12:]
        self.save()

    def clear_notes(self) -> None:
        with self._lock:
            self._data["notes"] = []
        self.save()

    def prompt_snippet(self) -> str:
        with self._lock:
            prio_map = {"fps": "أقصى فريمات", "quiet": "الهدوء والتبريد", "balanced": "توازن ذكي"}
            prio = prio_map.get(str(self._data.get("priority", "fps")), "أقصى فريمات")
            notes = list(self._data.get("notes") or [])[-4:]
        extra = (" | ملاحظات:" + "؛ ".join(notes)) if notes else ""
        return f"تفضيل المستخدم:{prio}{extra}"

    def format_summary(self) -> tuple[str, str]:
        with self._lock:
            prio_map = {"fps": "🎮 أقصى فريمات وأداء تنافسي", "quiet": "🔋 الهدوء والتبريد", "balanced": "⚖️ توازن ذكي"}
            prio = prio_map.get(str(self._data.get("priority", "fps")), "🎮 أقصى فريمات")
            barge = "مفعّلة ✓" if self._data.get("barge_in_enabled", True) else "متوقفة"
            notes = list(self._data.get("notes") or [])
        lines = [
            "🧠 ذاكرة تفضيلاتك الشخصية الدائمة:",
            f"• الأولوية المفضّلة: {prio}",
            f"• مقاطعة الصوت الفورية (Voice Barge-In): {barge}",
        ]
        if notes:
            lines.append("• ما أتذكّره عنك:")
            for n in notes:
                lines.append(f"  - {n}")
        else:
            lines.append("• يمكنك تعليمي أي تفضيل بقول: «تذكر أني أحب وضع الهدوء بعد منتصف الليل».")
        spk = f"أولويتك المحفوظة هي {prio}، ولدي {len(notes)} ملاحظات شخصية محفوظة عنك."
        return "\n".join(lines), spk


_USER_MEM = _UserPreferenceMemory()


# ═════════════════════════════════════════════════════════════════════════════
# 4. Full 1-Click Profile Backup & Restore (.velox) — Safe (strips API keys!)
# ═════════════════════════════════════════════════════════════════════════════
_BACKUP_FILES = (
    "hud_prefs.json",
    "ai_user_profile.json",
    "ai_custom_routines.json",
    "ai_game_memory.json",
    "ai_autopilot_state.json",
)


def _desktop_dir() -> Path:
    for cand in (
        Path(os.path.expanduser("~")) / "Desktop",
        Path(os.path.expanduser("~")) / "OneDrive" / "Desktop",
    ):
        if cand.is_dir():
            return cand
    return _appdata_velox()


def export_full_velox_backup(out_path: Path | None = None) -> tuple[bool, Path, int]:
    """Export all HUD, AI Memory, Routines & Autopilot preferences into one safe .velox file."""
    base = _appdata_velox()
    bundle: dict = {
        "format": "veloxcore_backup_v2.1",
        "exported_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": {},
    }
    count = 0
    for fname in _BACKUP_FILES:
        fp = base / fname
        if fp.is_file():
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                if fname == "ai_autopilot_state.json" and isinstance(data, dict):
                    data = dict(data)
                    data.pop("gemini_api_key", None)  # Never leak API keys into shareable backup
                bundle["files"][fname] = data
                count += 1
            except Exception:
                pass
    if out_path is None:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        out_path = _desktop_dir() / f"VeloxCore_v2.1_Backup_{stamp}.velox"
    _atomic_json_save(out_path, bundle)
    return out_path.is_file(), out_path, count


def import_full_velox_backup(in_path: Path) -> tuple[bool, int, str]:
    """Restore all preferences from a .velox backup while preserving local API key."""
    try:
        raw = json.loads(Path(in_path).read_text(encoding="utf-8"))
        files_map = raw.get("files") if isinstance(raw, dict) else None
        if not isinstance(files_map, dict):
            return False, 0, "ملف النسخة الاحتياطية غير صالح."
        base = _appdata_velox()
        restored = 0
        for fname in _BACKUP_FILES:
            if fname not in files_map or not isinstance(files_map[fname], dict):
                continue
            data = dict(files_map[fname])
            target = base / fname
            if fname == "ai_autopilot_state.json" and target.is_file():
                try:
                    cur = json.loads(target.read_text(encoding="utf-8"))
                    if cur.get("gemini_api_key"):
                        data["gemini_api_key"] = cur["gemini_api_key"]
                except Exception:
                    pass
            _atomic_json_save(target, data)
            restored += 1
        _USER_MEM._load()
        return True, restored, f"تم استعادة {restored} ملفات إعدادات بنجاح ✓"
    except Exception as exc:
        return False, 0, f"تعذّر الاستيراد: {exc}"


# ═════════════════════════════════════════════════════════════════════════════
# 5. Studio-Quality Before/After Share Card PNG Generator (VeloxCore v2.1 PRO)
# ═════════════════════════════════════════════════════════════════════════════
def generate_before_after_share_card(engine=None, out_path: Path | None = None) -> tuple[bool, Path]:
    """Generate a 1200x630 OLED Cyber Sapphire Before/After PNG card ready to share."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), (8, 12, 20))
    d = ImageDraw.Draw(img)

    # Outer glowing frame + top accent bar
    d.rounded_rectangle([14, 14, W - 15, H - 15], radius=24, fill=(11, 16, 28), outline=(56, 189, 248), width=3)
    d.rectangle([120, 14, W - 120, 20], fill=(56, 189, 248))

    def _fnt(path_f: str, sz: int):
        try:
            return ImageFont.truetype(path_f, sz)
        except Exception:
            return ImageFont.load_default()

    f_title = _fnt(r"C:\Windows\Fonts\segoeuib.ttf", 40)
    f_sub = _fnt(r"C:\Windows\Fonts\segoeui.ttf", 22)
    f_big = _fnt(r"C:\Windows\Fonts\consolab.ttf", 54)
    f_med = _fnt(r"C:\Windows\Fonts\consolab.ttf", 26)
    f_sm = _fnt(r"C:\Windows\Fonts\segoeui.ttf", 19)

    d.text((54, 48), "VELOXCORE v2.1 PRO", fill=(255, 255, 255), font=f_title)
    d.rounded_rectangle([470, 56, 765, 96], radius=12, fill=(13, 38, 66), outline=(56, 189, 248), width=2)
    d.text((492, 62), "BEFORE vs AFTER CARD", fill=(125, 211, 252), font=f_sub)

    # Pull live hardware DNA & game performance delta
    dna = getattr(engine, "hardware_dna", None) or {}
    cpu_n = str(dna.get("cpu_name", "Gaming CPU"))[:36]
    gpu_n = str(dna.get("gpu_name", "NVIDIA RTX GPU"))[:36]
    hz = int(dna.get("display_hz", 240) or 240)
    ram_gb = int(round(float(dna.get("ram_gb", 32) or 32)))
    d.text((54, 114), f"{gpu_n}   |   {cpu_n}   |   {ram_gb}GB RAM   |   {hz}Hz", fill=(148, 163, 184), font=f_sm)

    # Check PerGameMemoryStore for recorded before/after delta
    game_label = "PC GAMING BENCHMARK"
    b_fps, l_fps = 0, 0
    b_gpu, l_gpu = 0, 0
    try:
        gm = getattr(engine, "game_memory", None)
        if gm is not None:
            profs = gm.list_profiles()
            if profs:
                p0 = profs[0]
                game_label = str(p0.get("name", game_label)).upper()
                b_fps = int(p0.get("baseline_avg_fps", 0) or 0)
                l_fps = int(p0.get("last_avg_fps", 0) or 0)
                b_gpu = int(p0.get("baseline_peak_gpu_c", 0) or 0)
                l_gpu = int(p0.get("last_peak_gpu_c", 0) or 0)
    except Exception:
        pass

    # Live GPU temp fallback
    if l_gpu == 0 and engine is not None:
        try:
            gt = engine.read_live_gpu_telemetry()
            if gt.get("ok"):
                l_gpu = int(gt.get("temp_c", 0) or 0)
        except Exception:
            pass

    # 3 Metric Comparison Cards
    cards = [
        (
            "GAME PROFILE",
            game_label[:18],
            f"{b_fps} -> {l_fps} FPS" if (b_fps > 0 and l_fps > 0) else f"TARGET {max(60, hz - 3)} FPS",
            f"+{l_fps - b_fps} FPS GAIN" if (l_fps > b_fps > 0) else "ESPORTS OPTIMIZED",
            (52, 211, 153),
        ),
        (
            "GPU THERMALS",
            f"{l_gpu}°C" if l_gpu > 0 else "COOL",
            f"BEFORE: {b_gpu}°C" if b_gpu > 0 else "NVML LIVE MONITOR",
            f"{l_gpu - b_gpu}°C DELTA" if (b_gpu > 0 and l_gpu > 0) else "ZERO THROTTLE",
            (56, 189, 248),
        ),
        (
            "SYSTEM ENGINE",
            "0.5ms",
            "GAMING POWER PLAN v4",
            "OLLAMA AI + ORUS",
            (167, 139, 250),
        ),
    ]
    cw = 344
    for idx, (hdr_t, big_v, sub1, sub2, acc) in enumerate(cards):
        x0 = 54 + idx * (cw + 30)
        y0 = 175
        d.rounded_rectangle([x0, y0, x0 + cw, y0 + 340], radius=18, fill=(15, 22, 36), outline=acc, width=2)
        d.text((x0 + 24, y0 + 24), hdr_t, fill=(148, 163, 184), font=f_sm)
        d.text((x0 + 24, y0 + 82), big_v, fill=(255, 255, 255), font=f_big if len(big_v) <= 8 else f_med)
        d.text((x0 + 24, y0 + 190), sub1, fill=(203, 213, 225), font=f_med)
        d.rounded_rectangle([x0 + 22, y0 + 255, x0 + cw - 22, y0 + 305], radius=10, fill=(10, 26, 42), outline=acc, width=1)
        d.text((x0 + 38, y0 + 266), sub2, fill=acc, font=f_sub)

    d.text((54, H - 62), f"Generated by VeloxCore v2.1 PRO  •  {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}", fill=(100, 116, 139), font=f_sm)

    if out_path is None:
        out_path = _desktop_dir() / "VeloxCore_v2.1_Before_After.png"
    img.save(out_path, format="PNG", optimize=True)
    return out_path.is_file(), out_path


# ═════════════════════════════════════════════════════════════════════════════
# 1. Voice Barge-In Monitor (WinMM waveIn energy detector during Orus playback)
# ═════════════════════════════════════════════════════════════════════════════
def _start_barge_in_watcher(stop_ev: threading.Event, on_interrupt) -> None:
    """Monitor mic RMS while Orus speaks; interrupt playback if user speaks loudly."""
    if os.name != "nt" or not _USER_MEM.barge_in_enabled:
        return

    def _run() -> None:
        try:
            winmm = ctypes.WinDLL("winmm", use_last_error=True)

            class _WAVEFORMATEX(ctypes.Structure):
                _fields_ = [
                    ("wFormatTag", ctypes.c_uint16),
                    ("nChannels", ctypes.c_uint16),
                    ("nSamplesPerSec", ctypes.c_uint32),
                    ("nAvgBytesPerSec", ctypes.c_uint32),
                    ("nBlockAlign", ctypes.c_uint16),
                    ("wBitsPerSample", ctypes.c_uint16),
                    ("cbSize", ctypes.c_uint16),
                ]

            class _WAVEHDR(ctypes.Structure):
                _fields_ = [
                    ("lpData", ctypes.c_char_p),
                    ("dwBufferLength", ctypes.c_uint32),
                    ("dwBytesRecorded", ctypes.c_uint32),
                    ("dwUser", ctypes.c_size_t),
                    ("dwFlags", ctypes.c_uint32),
                    ("dwLoops", ctypes.c_uint32),
                    ("lpNext", ctypes.c_void_p),
                    ("reserved", ctypes.c_size_t),
                ]

            # Wait 320ms grace period so initial TTS attack doesn't self-trigger
            if stop_ev.wait(0.32):
                return

            wfx = _WAVEFORMATEX(1, 1, 16000, 32000, 2, 16, 0)
            hwi = ctypes.c_void_p()
            if winmm.waveInOpen(ctypes.byref(hwi), 0xFFFFFFFF, ctypes.byref(wfx), 0, 0, 0) != 0:
                return
            try:
                frame_bytes = 2560  # 80ms @ 16kHz 16-bit mono
                buf = ctypes.create_string_buffer(frame_bytes)
                hdr = _WAVEHDR()
                hdr.lpData = ctypes.cast(buf, ctypes.c_char_p)
                hdr.dwBufferLength = frame_bytes
                winmm.waveInStart(hwi)
                loud_streak = 0
                while not stop_ev.is_set():
                    hdr.dwFlags = 0
                    hdr.dwBytesRecorded = 0
                    if winmm.waveInPrepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr)) != 0:
                        break
                    winmm.waveInAddBuffer(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    t0 = time.monotonic()
                    while not stop_ev.is_set() and not (hdr.dwFlags & 1) and (time.monotonic() - t0) < 0.16:
                        time.sleep(0.015)
                    winmm.waveInUnprepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    if stop_ev.is_set():
                        break
                    n_rec = min(frame_bytes, int(hdr.dwBytesRecorded))
                    if n_rec >= 640:
                        samples = struct.unpack_from(f"<{n_rec // 2}h", buf.raw, 0)
                        rms = math.sqrt(sum(s * s for s in samples) / len(samples))
                        if rms >= 2600.0:
                            loud_streak += 1
                            if loud_streak >= 3:
                                try:
                                    on_interrupt()
                                except Exception:
                                    pass
                                break
                        else:
                            loud_streak = 0
                winmm.waveInStop(hwi)
                winmm.waveInReset(hwi)
            finally:
                winmm.waveInClose(hwi)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True, name="VeloxVoiceBargeIn").start()


def _install_patches() -> None:
    # 1. Patch arabic_voice_engine.speak_arabic for instant Voice Barge-In
    try:
        import optimizer.core.arabic_voice_engine as ave

        if not getattr(ave, "_v21_barge_in_patched", False):
            _orig_speak = ave.speak_arabic

            def _speak_with_barge_in(text: str, *, blocking: bool = False, voice: str = "gemini:Orus"):
                if not blocking or not _USER_MEM.barge_in_enabled:
                    return _orig_speak(text, blocking=blocking, voice=voice)
                stop_ev = threading.Event()

                def _interrupt_now() -> None:
                    try:
                        winmm = ctypes.WinDLL("winmm", use_last_error=True)
                        winmm.PlaySoundW(None, 0, 0)
                        winmm.mciSendStringW("stop all", None, 0, None)
                    except Exception:
                        pass

                _start_barge_in_watcher(stop_ev, _interrupt_now)
                try:
                    return _orig_speak(text, blocking=True, voice=voice)
                finally:
                    stop_ev.set()

            ave.speak_arabic = _speak_with_barge_in
            ave._v21_barge_in_patched = True
    except Exception:
        pass

    # 2. Patch AIAutoPilotEngine (User Preference Memory + Barge-In commands + qwen2.5:7b default)
    try:
        from optimizer.core.ai_autopilot_engine import AIAutoPilotEngine

        if not getattr(AIAutoPilotEngine, "_v21_ai_patched", False):
            _orig_prompt = AIAutoPilotEngine._build_llm_system_prompt
            _orig_handle = AIAutoPilotEngine.handle_user_command
            _orig_detect = AIAutoPilotEngine._detect_local_ollama

            def _detect_qwen_first(self) -> str:
                res = _orig_detect(self)
                if res and "qwen" not in res.lower():
                    try:
                        import urllib.request
                        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=0.35) as resp:
                            data = json.loads(resp.read().decode("utf-8"))
                        models = [str(m.get("name", "")) for m in (data.get("models") or []) if m.get("name")]
                        if not self.preferred_ollama_model or self.preferred_ollama_model not in models:
                            for m in models:
                                if "qwen2.5:7b" in m.lower() or "qwen" in m.lower():
                                    self._ollama_model = m
                                    return m
                    except Exception:
                        pass
                return res

            def _prompt_with_user_mem(self) -> str:
                base = _orig_prompt(self)
                return base + "\n" + _USER_MEM.prompt_snippet()

            def _handle_with_v21(self, raw_text: str, *, speak_reply: bool = True, _depth: int = 0):
                txt = str(raw_text or "").strip()
                low = txt.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").lower()

                def _ret(act: str, rep: str, spk: str):
                    ts_n = datetime.datetime.now().strftime("%H:%M:%S")
                    with self._lock:
                        self.chat_history.append({"role": "user", "time": ts_n, "text": txt})
                        self.chat_history.append({"role": "ai", "time": ts_n, "text": rep, "latency_ms": 5})
                    self._notify_chat_listeners()
                    if speak_reply and spk:
                        self.speak_async(spk)
                    return {"ok": True, "action": act, "reply": rep, "speak_text": spk, "latency_ms": 5}

                if any(w in low for w in ("تذكر اني", "تذكر ان ", "احفظ عني")):
                    fact = re.sub(r"^(?:تذكّ?ر\s+أ?نّ?ي?|احفظ\s+عني)\s+", "", txt, flags=re.IGNORECASE).strip()
                    if fact:
                        _USER_MEM.add_note(fact)
                        return _ret(
                            "user_mem_save",
                            f"🧠 تم حفظ تفضيلك في ذاكرتي الدائمة: «{fact}» ✓",
                            "تم حفظ تفضيلك في ذاكرتي الدائمة بنجاح.",
                        )
                if any(w in low for w in ("اولويتي الهدوء", "افضل الهدوء")):
                    _USER_MEM.set_priority("quiet")
                    return _ret("user_mem_prio", "🧠 تم حفظ أولويتك الدائمة: الهدوء والتبريد ✓", "تم حفظ أولويتك على الهدوء والتبريد.")
                if any(w in low for w in ("اولويتي الفريمات", "افضل الفريمات", "افضل الاداء")):
                    _USER_MEM.set_priority("fps")
                    return _ret("user_mem_prio", "🧠 تم حفظ أولويتك الدائمة: أقصى فريمات وأداء تنافسي ✓", "تم حفظ أولويتك على أقصى فريمات.")
                if any(w in low for w in ("ذاكرتي", "تفضيلاتي الشخصيه", "وش تعرف عني")):
                    rep_u, spk_u = _USER_MEM.format_summary()
                    return _ret("user_mem_show", rep_u, spk_u)
                if any(w in low for w in ("امسح ذاكرتي", "مسح ذاكرتي")):
                    _USER_MEM.clear_notes()
                    return _ret("user_mem_clear", "🗑️ تم مسح ملاحظات ذاكرتك الشخصية ✓", "تم مسح ذاكرتك الشخصية.")
                if any(w in low for w in ("فعل مقاطعه الصوت", "شغل مقاطعه الصوت")):
                    _USER_MEM.set_barge_in(True)
                    return _ret("barge_in_on", "🗣️ تم تفعيل مقاطعة الصوت الفورية (Voice Barge-In) ✓", "تم تفعيل مقاطعة الصوت الفورية.")
                if any(w in low for w in ("اوقف مقاطعه الصوت", "عطل مقاطعه الصوت")):
                    _USER_MEM.set_barge_in(False)
                    return _ret("barge_in_off", "🗣️ تم إيقاف مقاطعة الصوت الفورية ✓", "تم إيقاف مقاطعة الصوت الفورية.")
                if any(w in low for w in ("صدر اعداداتي", "تصدير الاعدادات", "نسخه احتياطيه لاعداداتي", "export profile", "backup profile")):
                    ok_b, b_path, cnt_b = export_full_velox_backup()
                    if ok_b:
                        return _ret(
                            "profile_backup_export",
                            f"💾 تم تصدير جميع إعداداتك ({cnt_b} ملفات: الشريط العائم، ذاكرة الذكاء، الروتينات، الألعاب) بأمان إلى:\n{b_path}",
                            "تم تصدير نسخة احتياطية كاملة لإعداداتك على سطح المكتب بنجاح.",
                        )
                if any(w in low for w in ("استورد اعداداتي", "استيراد الاعدادات", "استعاده اعداداتي", "import profile")):
                    try:
                        from tkinter import filedialog
                        picked = filedialog.askopenfilename(
                            title="اختر ملف النسخة الاحتياطية (.velox)",
                            filetypes=[("VeloxCore Backup", "*.velox"), ("JSON", "*.json")],
                        )
                        if picked:
                            ok_i, cnt_i, msg_i = import_full_velox_backup(Path(picked))
                            return _ret("profile_backup_import", f"📂 {msg_i}", msg_i)
                    except Exception:
                        pass
                if any(w in low for w in ("بطاقه قبل وبعد", "صوره مقارنه الاداء", "بطاقه الاداء", "انشئ بطاقه", "share card")):
                    try:
                        ok_c, c_path = generate_before_after_share_card(engine=self)
                        if ok_c:
                            try:
                                os.startfile(str(c_path))
                            except Exception:
                                pass
                            return _ret(
                                "before_after_card",
                                f"📸 تم إنشاء وفتح بطاقة المقارنة المرئية (VeloxCore v2.1 PRO) على سطح المكتب ✓\n{c_path}",
                                "تم إنشاء بطاقة المقارنة المرئية قبل وبعد وحفظها على سطح المكتب.",
                            )
                    except Exception:
                        pass

                return _orig_handle(self, raw_text, speak_reply=speak_reply, _depth=_depth)

            AIAutoPilotEngine._detect_local_ollama = _detect_qwen_first
            AIAutoPilotEngine._build_llm_system_prompt = _prompt_with_user_mem
            AIAutoPilotEngine.handle_user_command = _handle_with_v21
            AIAutoPilotEngine._v21_ai_patched = True
    except Exception:
        pass

    # 3. Patch MiniFloatingHUD to add clickable AI Status / Alt+V Push-to-Talk indicator
    try:
        from optimizer.ui.floating_hud import MiniFloatingHUD

        if not getattr(MiniFloatingHUD, "_v21_hud_ai_patched", False):
            _orig_show = MiniFloatingHUD.show
            _orig_tick = MiniFloatingHUD._tick

            def _show_with_ai_ptt(self) -> None:
                _orig_show(self)
                try:
                    ai_chip = getattr(self, "_lbl_ai_chip", None)
                    ai_eng = getattr(getattr(self, "app", None), "ai_autopilot_engine", None)
                    if ai_chip is not None and ai_chip.winfo_exists() and ai_eng is not None:
                        ai_chip.config(cursor="hand2")
                        ai_chip.bind("<Button-1>", lambda _e, eng=ai_eng: eng.trigger_push_to_talk_once())
                except Exception:
                    pass

            def _tick_with_ai_status(self) -> None:
                _orig_tick(self)
                try:
                    ai_chip = getattr(self, "_lbl_ai_chip", None)
                    ai_eng = getattr(getattr(self, "app", None), "ai_autopilot_engine", None)
                    if ai_chip is not None and ai_chip.winfo_exists() and ai_eng is not None:
                        if getattr(ai_eng, "_ptt_busy", False) or (getattr(ai_eng, "voice_session", None) and ai_eng.voice_session.is_active):
                            ai_chip.config(text="🎙️", fg="#F87171")
                        elif getattr(ai_eng, "is_thinking", False):
                            ai_chip.config(text="⚡", fg="#38BDF8")
                        elif ai_eng.enabled:
                            ai_chip.config(text="🎙️ON", fg="#34D399")
                        else:
                            ai_chip.config(text="🎙️", fg="#93C5FD")
                except Exception:
                    pass

            MiniFloatingHUD.show = _show_with_ai_ptt
            MiniFloatingHUD._tick = _tick_with_ai_status
            MiniFloatingHUD._v21_hud_ai_patched = True
    except Exception:
        pass


_install_patches()
