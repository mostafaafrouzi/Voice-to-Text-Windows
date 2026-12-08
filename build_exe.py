"""
اسکریپت ساخت بسته اجرایی ویندوز با PyInstaller.
اجرا: python build_exe.py
خروجی: dist/VoiceToText/VoiceToText.exe
"""
import argparse
import sys
import subprocess
from pathlib import Path


def main():
    project_root = Path(__file__).parent.resolve()
    parser = argparse.ArgumentParser(description="Build the portable Windows application.")
    parser.add_argument("--distpath", type=Path, default=project_root / "dist")
    dist_dir = parser.parse_args().distpath.resolve()
    assets_dir = project_root / "assets"
    spec_file = project_root / "VoiceToText.spec"

    print("=" * 60)
    print("  Voice-to-Text Windows - EXE Builder")
    print("=" * 60)

    # اطمینان از نصب PyInstaller
    try:
        import PyInstaller
        print(f"[OK] PyInstaller {PyInstaller.__version__} found.")
    except ImportError:
        print("[ERROR] Install requirements.txt before building.")
        sys.exit(1)

    # ساخت فایل .spec
    from tools.prepare_models import ROOT, prepare
    prepare()
    datas = [f"(r'{ROOT}', 'assets/models')"]

    # اضافه کردن فایل‌های speech_recognition (شامل flac-win32.exe جهت تبدیل FLAC)
    try:
        from PyInstaller.utils.hooks import collect_data_files
        sr_datas = collect_data_files('speech_recognition')
        for src, dest in sr_datas:
            datas.append(f"(r'{src}', r'{dest}')")
        print(f"[OK] {len(sr_datas)} speech_recognition data files (including flac-win32.exe) collected.")
    except Exception as e:
        print(f"[WARNING] Could not collect speech_recognition data files: {e}")

    from PyInstaller.utils.hooks import collect_dynamic_libs
    sounddevice_libs = collect_dynamic_libs("_sounddevice_data") + collect_dynamic_libs("vosk")

    # اضافه کردن آیکون‌ها و دارایی‌های برنامه
    ico_file = assets_dir / "icon.ico"
    png_file = assets_dir / "icon.png"
    check_file = assets_dir / "check.png"
    fonts_path = assets_dir / "fonts"

    if ico_file.exists():
        datas.append(f"(r'{ico_file}', 'assets')")
    if png_file.exists():
        datas.append(f"(r'{png_file}', 'assets')")
    if check_file.exists():
        datas.append(f"(r'{check_file}', 'assets')")

    if fonts_path.exists():
        # اضافه کردن تمام فایل‌های فونت
        font_files = sorted(fonts_path.glob("Vazirmatn-*.ttf"))

        for f in font_files:
            datas.append(f"(r'{f}', 'assets/fonts')")
        print(f"[OK] {len(font_files)} Vazirmatn font files added.")
    else:
        print("[WARNING] fonts directory not found — UI will fall back to Segoe UI.")

    for name in ("LICENSE", "THIRD_PARTY.md"):
        datas.append(f"(r'{project_root / name}', 'licenses')")
    for path in sorted((project_root / "licenses").glob("*.txt")):
        datas.append(f"(r'{path}', 'licenses')")
    datas.append(f"(r'{fonts_path / 'OFL.txt'}', 'licenses')")

    datas_str = ",\n        ".join(datas)

    icon_spec = f"r'{ico_file}'" if ico_file.exists() else "None"

    spec_content = f"""# -*- mode: python ; coding: utf-8 -*-
# VoiceToText Windows — PyInstaller Spec File (Auto-generated)

a = Analysis(
    [r'{project_root / "main.py"}'],
    pathex=[r'{project_root}'],
    binaries={sounddevice_libs!r},
    datas=[
    {datas_str}
    ],
    hiddenimports=[
        'PySide6',
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'speech_recognition',
        'sounddevice',
        '_cffi_backend',
        'win32clipboard',
        'win32con',
        'win32api',
        'numpy',
        'winsound',
        'wave',
        'winreg',
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=['PyQt6', 'matplotlib', 'pandas', 'scipy', 'PIL', 'tk', 'tkinter',
              'google.cloud', 'openai', 'groq', 'faster_whisper', 'whisper',
              'soundfile', 'onnxruntime'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='VoiceToText',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon={icon_spec},
    version_file=None,
    uac_admin=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='VoiceToText',
)
"""

    spec_file.write_text(spec_content, encoding="utf-8")
    print(f"[OK] Spec file written: {spec_file}")

    # اجرای PyInstaller
    print("\n[..] Building EXE — this may take 1-3 minutes...")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(dist_dir), str(spec_file)]
    result = subprocess.run(cmd, cwd=str(project_root))

    if result.returncode == 0:
        exe_path = dist_dir / "VoiceToText" / "VoiceToText.exe"
        if exe_path.exists():
            size_mb = exe_path.stat().st_size / (1024 * 1024)
            print("")
            print("=" * 60)
            print("  [OK] Build Successful!")
            print(f"  Output: {exe_path}")
            print(f"  Size: {size_mb:.1f} MB")
            print("=" * 60)
        else:
            sys.exit("[ERROR] EXE not found in dist/VoiceToText/ after build.")
    else:
        print(f"\n[ERROR] PyInstaller failed with code {result.returncode}")
        sys.exit(1)


if __name__ == "__main__":
    main()
