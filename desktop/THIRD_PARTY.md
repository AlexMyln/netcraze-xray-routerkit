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

The LGPL-3.0/GPL-3.0 texts are copied verbatim from the official Qt `v6.8.3`
source, `qtbase/LICENSES/`. Qt/PySide6 6.8.3 matching sources are at
[Qt 6.8.3 archives](https://download.qt.io/archive/qt/6.8/6.8.3/single/)
and [PySide 6.8.3 source](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.8.3).

Seed verification also uses [PyCA cryptography](https://github.com/pyca/cryptography)
(Apache-2.0/BSD), CFFI (MIT) and pycparser (BSD). Their matching distribution
notices are copied alongside the application. Ed25519 uses the library primitive.
The private CI Entware candidate is not a published binary distribution.
