# PyInstaller spec: pyinstaller packaging/bioimage.spec  (run from the project folder)
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
for package in ("torchxrayvision",):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h

# torchvision loads its native operators (_C_stable, image_stable) by file path, so
# PyInstaller does not see them; without them "torchvision::nms does not exist".
import importlib.util
from pathlib import Path
vision = Path(importlib.util.find_spec("torchvision").origin).parent
for library in vision.iterdir():
    if library.suffix.lower() in (".so", ".pyd", ".dll"):
        binaries.append((str(library), "torchvision"))

a = Analysis(
    ["launcher.py"],
    pathex=[".."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ["skimage.feature._hog"],
    excludes=["pytest", "h5py", "tkinter", "IPython", "jupyter", "notebook", "scripts", "tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="BioImage Explorer",
          console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="BioImage Explorer")
