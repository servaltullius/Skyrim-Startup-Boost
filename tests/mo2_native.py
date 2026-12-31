"""What the tests of the MO2 builds share: the official sources, single functions of them, and small programs built against its Qt."""
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ".local/moBuild138"
SOURCE = BUILD / "out/modorganizer_super/modorganizer/src"
QT = BUILD / "qt/6.7.1/msvc2019_64"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat")
READY = SOURCE.is_dir() and QT.is_dir()


def body(text, start, name=None):
    """One function of MO2, as a function of another class when it has a name."""
    at = text.index(start)
    found = text[at:text.index("\n}\n", at) + 3]
    return found.replace("ModInfoRegular", name) if name else found


def run_native(case, work, name, *args):
    """Build one test program against the Qt of MO2, and run it."""
    (work / "build.cmd").write_text(
        f'@call "{VCVARS}" >nul 2>&1\n@cl /nologo /std:c++20 /EHsc /O2 /MD /W3 /utf-8 /permissive- /Zc:__cplusplus /DUNICODE '
        f'/D_UNICODE /DNOMINMAX /I. /I"{QT}/include" /I"{QT}/include/QtCore" /I"{QT}/include/QtGui" /I"{QT}/include/QtWidgets" {name}.cpp '
        f'/link /LIBPATH:"{QT}/lib" Qt6Core.lib Qt6Gui.lib Qt6Widgets.lib Advapi32.lib\n')
    done = subprocess.run(["cmd", "/c", str(work / "build.cmd")], cwd=work, capture_output=True, text=True, errors="replace")
    case.assertEqual(done.returncode, 0, done.stdout[-3000:])
    return subprocess.run([work / f"{name}.exe", *args], cwd=work, capture_output=True, text=True, errors="replace",
                          env=os.environ | {"PATH": f"{QT / 'bin'};{os.environ['PATH']}"}, timeout=120)
