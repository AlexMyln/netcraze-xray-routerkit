# Portable preview dependencies

The application uses CPython (PSF license), Qt for Python / PySide6 and Shiboken
(LGPLv3/GPLv3 or commercial Qt terms), and PyInstaller's bootloader (GPL with
its distribution exception). Qt remains in shared, replaceable libraries in the
portable directory. Do not convert this build into a statically linked bundle.

Bundled notices are in `licenses/`; project code is MIT (`LICENSE`). Dependency
versions and wheel hashes are in `desktop/requirements.lock` in the source
repository. Matching upstream sources and licensing details are available from
[Qt for Python](https://code.qt.io/pyside/pyside-setup.git/),
[CPython](https://github.com/python/cpython),
[PyInstaller](https://github.com/pyinstaller/pyinstaller), and the corresponding
versioned PyPI release pages. No commercial signing account or production key
is created by this preview build.
