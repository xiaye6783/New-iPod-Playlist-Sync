# Third-Party Notices

## music-unlock (vendored decoder)

The `src/ipod_cli/media_unlock/` directory is adapted from
[music-unlock](https://github.com/zqy857/music-unlock), pinned at commit
`1430b2971056beba4038de0abdc34d2e3bd68c8c`. It provides the pure-Python
decoder used when the user explicitly converts a local NCM, MGG, MFLAC, KGG,
KGM, or KGMA file. The upstream MIT license is included as
`licenses/music-unlock-MIT.txt`.

music-unlock is licensed under the MIT License. Copyright (c) 2026 zqy857.

## iOpenPod (vendored subset)

The `src/iopenpod/` directory in this repository is a **trimmed subset** of
[iOpenPod](https://github.com/TheRealSavi/iOpenPod) by John Gibbons, used under
the MIT License.

Files under `src/iopenpod/` are copied **unmodified** from upstream except for
`src/iopenpod/device/__init__.py`, which was rewritten to expose only the
handful of entry points this project needs instead of importing the whole
device layer.

Vendored scope:
- `itunesdb_shared/`, `itunesdb_parser/`, `itunesdb_writer/` — iTunesDB
  binary format read/write and HASH58/HASH72/HASHAB signing
- `artworkdb_shared/`, `artworkdb_parser/`, `artworkdb_writer/` — ArtworkDB
  and `.ithmb` cover-art encoding
- `device/` — subset: device model tables, capabilities, SysInfo parsing,
  HASH58 checksum wiring, and the FAT32-safe write path
  (`durability.py`, `write_guard.py`, `filesystem_profile.py`, `path_safety.py`)

Upstream commit this was trimmed from:
`a202424` (iOpenPod v1.68.1)

iOpenPod is licensed under the MIT License:

```
MIT License

Copyright (c) John Gibbons

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## KuGouMusicApi — bundled in desktop releases

Desktop release archives ship `node_api/kugou_api/`, an unmodified copy of
[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi) pinned at
commit `a1c2a1e792622b3ae054b56d08791a3fb8e133f2`. It provides the local
loopback service used for Kugou SMS login. The upstream MIT license is also
included as `licenses/KuGouMusicApi-MIT.txt` and `node_api/kugou_api/LICENSE`.

The project is licensed under the MIT License. Copyright (c) 2023 MakcRe.

## calcHashAB.wasm

`src/iopenpod/itunesdb_writer/wasm/calcHashAB.wasm` comes from
[dstaley/hashab](https://github.com/dstaley/hashab) (clean-room HASHAB
implementation). It is unused by this project's Classic-only code path but is
retained alongside the vendored writer for completeness.

## Node.js runtime (bundled in desktop releases)

Desktop release archives ship an **unmodified** official Node.js executable so
that the bundled NetEase Cloud Music API can run without
requiring the user to install Node. The version is pinned in
`tools/bundle_node_api.py`; the licence text that ships inside the official
archive is redistributed alongside it as `node_api/NODE-LICENSE`.

Node.js is licensed under the MIT License:

```
Copyright Node.js contributors. All rights reserved.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to
deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
IN THE SOFTWARE.
```

Node's own licence file also carries the licences of the third-party libraries
compiled into the binary — see `node_api/NODE-LICENSE`.

## NetEase Cloud Music API (api-enhanced) — bundled in desktop releases

Desktop release archives ship `node_api/api/` — an unmodified copy of
[`@neteasecloudmusicapienhanced/api`](https://www.npmjs.com/package/@neteasecloudmusicapienhanced/api)
(a fork of Binaryify/NeteaseCloudMusicApi), including its `node_modules`, so the
"download from NetEase Cloud Music" feature works out of the box. The upstream
`LICENSE` is redistributed alongside it as `node_api/api/LICENSE`.

This project does **not** claim any affiliation with NetEase. The bundled API is
an unofficial, community-maintained client; users are responsible for complying
with NetEase's terms of service.

api-enhanced is licensed under the MIT License:

```
The MIT License (MIT)

Copyright (c) 2013-2022 Binaryify

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## QQMusicApi / qqmusic-api-python 0.9.0

The QQ Music integration uses
[`qqmusic-api-python`](https://pypi.org/project/qqmusic-api-python/) version
0.9.0 from [QQMusicApi](https://github.com/L-1124/QQMusicApi). Desktop
releases bundle the Python package in the embedded runtime. The corresponding
upstream source for this pinned version is available from the project link
above.

QQMusicApi is licensed under the GNU General Public License, version 3 or (at
your option) any later version. The complete license text is distributed as
`Resources/licenses/QQMusicApi-GPL-3.0.txt` in the macOS application and as
`licenses/QQMusicApi-GPL-3.0.txt` in this source tree.

The embedded macOS build pins QQMusicApi's `cryptography` dependency to 48.0.1,
the newest compatible release used here that provides an official macOS
Universal 2 wheel for both Intel and Apple Silicon.

This project is not affiliated with Tencent or QQ Music. The integration is an
unofficial client. It only requests complete MP3 resources that the signed-in
account is permitted to access; it does not request or decrypt MGG, MFLAC, or
other encrypted media containers.

## CPython runtime (bundled in desktop releases)

Windows release archives embed a CPython runtime via
[serious-python](https://github.com/flet-dev/serious-python) (Apache-2.0), which
in turn bundles a `python-build-standalone` CPython build (PSF licence). The
licence files for both are included in the bundle's `Lib/` and alongside
`serious_python_windows_plugin.dll`.

## FFmpeg 7.1.3 and LAME 3.100 (bundled in macOS releases)

macOS releases include a Universal `bin/ffmpeg` executable used for local audio
and video conversion. It is built from the unmodified official FFmpeg 7.1.3
source with static LAME 3.100 MP3 encoding support. The build does not enable
FFmpeg's GPL, version 3, or nonfree modes; FFmpeg is distributed under LGPL
2.1 or later, and LAME is distributed under LGPL 2 or later.

The corresponding license texts are included under `Resources/licenses/`.
The exact official source archives used for the bundled executable are included
under `Resources/sources/`, and the reproducible build commands are implemented
in `tools/build_macos_release.py` in this project's source distribution.

FFmpeg: https://ffmpeg.org/ — Copyright (c) the FFmpeg developers.

LAME: https://lame.sourceforge.io/ — Copyright (c) the LAME developers.
