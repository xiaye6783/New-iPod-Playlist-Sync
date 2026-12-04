<p align="center">
  <img src="app/assets/images/app_icon.png" width="120" alt="iPod Playlist Sync 应用图标">
</p>

# iPod-Playlist-Sync

一个面向经典 iPod 的桌面端音乐与媒体管理工具，支持 macOS 和 Windows。

项目基于 [Cle2333/iPod-Playlist-Sync](https://github.com/Cle2333/iPod-Playlist-Sync)
继续开发，保留原项目的 iPod 数据库、ArtworkDB、HASH58 签名和网易云音乐同步能力，
并扩展了图形界面、QQ 音乐、本地媒体管理、格式转换、照片与视频管理、设备信息以及
机械硬盘友好的低负载读写流程。

> 本项目不提供、不内置、不分发音乐内容，也不绕过音乐平台的付费权限。请只处理自己
> 拥有合法使用权的内容，并遵守所在地区法律和相关平台协议。

## 下载与系统要求

### 桌面系统兼容性

| 系统 | 最低版本 | 支持架构 | 当前状态 |
| --- | --- | --- | --- |
| macOS | **macOS 11 Big Sur** | Intel x86_64、Apple Silicon arm64 | 0.4.1 已构建并验证 Universal App 的部署目标 |
| Windows | **Windows 10 64 位** | x86_64（x64） | 0.4.1 已使用 Windows 原生工具链构建 |
| Windows 11 ARM | Windows 11 | 通过系统的 x64 仿真运行 | 可使用 x64 包；不是原生 ARM64 构建 |
| Windows 7/8.1 | - | - | 不支持 |
| Windows 32 位 | - | x86 | 不支持 |

macOS 的最低版本由 Xcode 工程、Podfile 和发行构建脚本统一设置为 `11.0`。构建器会
检查安装包内全部 Mach-O 二进制，任何依赖要求高于 macOS 11 都会使构建失败。

### 发行包

macOS Universal（Intel 与 Apple Silicon 通用）：

```text
dist/iPod-Playlist-Sync-macOS-0.4.1-Universal.zip
```

Windows 10/11 x64：

```text
release/iPod-Playlist-Sync-v0.4.1-windows-x64.zip
```

0.4.1 的完整更新内容、系统要求、安装步骤和校验信息见
[0.4.1 发布说明](release/0.4.1-发布说明.md)。

完整源码与两平台发行产物：

```text
dist/iPod-Playlist-Sync-Source-0.4.1-with-Releases.zip
```

发行文件校验：

| 文件 | 大小 | SHA-256 |
| --- | ---: | --- |
| `iPod-Playlist-Sync-macOS-0.4.1-Universal.zip` | 252,135,406 字节 | `7dc14af8c44996bd2226b741baaa253f9689f921292d5afa61b002e262437a78` |
| `iPod-Playlist-Sync-v0.4.1-windows-x64.zip` | 141,677,918 字节 | `1bb052cf032cb8bf91860fa71032f006c77c8ac07e48aed18552283ce0f09fbe` |

发行包已经包含应用运行所需的 Python、Node.js、FFmpeg 和相关依赖，不需要用户另外
安装 Python、Flutter、uv 或 Node.js。

### 0.4.1 更新摘要

- 补全简体中文、繁體中文、English、日本語和한국어五种界面语言，任务、状态和设备管理文案会跟随界面语言显示。
- 改善启动时的 iPod 后台扫描和状态刷新，避免慢速设备读取被误报为后端超时。
- 修复安全弹出后的设备状态、二维码登录弹窗关闭后的后台任务，以及 Windows 平台提示不符合系统习惯的问题。
- 修复编辑 iPod 曲目信息时只更新数据库、没有把标题、艺人、专辑、发行日期和歌词写回媒体文件的问题。
- Windows 应用数据目录统一为 `%APPDATA%\com.xiaye.ipod-playlist-sync\data`，并保留旧目录数据迁移能力。

## 主要功能

### iPod 音乐管理

- 拖拽或批量选择本地歌曲并导入 iPod。
- 查看、播放、暂停、搜索和批量删除设备内歌曲。
- 新建、改名和删除 iPod 播放列表，向播放列表添加或移除歌曲。
- 编辑歌曲封面、标题、艺人、专辑、发行日期和歌词。
- 支持导入 `.lrc` 歌词；MP3 使用 ID3v2.3 标签，并按 iTunes 兼容方式保存歌词。
- 导入前检查内容摘要和文件名冲突，可选择替换或跳过。
- 数据库写入失败时回滚本次文件和标签修改，减少半完成写入与孤儿文件。

### 照片与视频

- “iPod 相册”按照片和视频分栏管理。
- 支持拖拽导入、预览、打开、多选和批量删除。
- 根据已识别的 iPod 型号检测照片与视频能力；不支持时停用写入并说明原因。

### 设备与个人信息

- 查看设备名称、型号、序列号、固件版本、电量、磁盘格式、总容量和可用容量。
- 编辑 iPod 名称并安全弹出设备。
- 管理通讯录、日历、待办事项和 `Notes` 备忘录，支持多语言文本和再次编辑。
- 任务队列集中显示导入、删除、转换和同步进度，并支持取消等待中的任务。
- 设备插入后按需扫描；内容发生变化时才刷新，避免机械硬盘被反复全盘读取。

### 在线音乐平台

- 支持网易云音乐和 QQ 音乐账号。
- 平台账号、歌单、缓存、下载记录和登录状态相互隔离。
- 登录后显示对应平台的歌单、收藏与搜索入口。
- 仅下载当前账号有权访问的完整歌曲；会员或购买权限不足时会显示相应提示。
- 关闭二维码登录窗口后会立即取消登录轮询，不在后台遗留登录任务。

### 格式转换

- 常见音频和视频输入可转换为 MP3 或 WAV。
- 可识别 NCM、MGG、MFLAC、KGG、KGM 和 KGMA 等媒体容器。
- 加密媒体会先尝试使用本地可用的合法解码信息进行解包，再交给 FFmpeg 转换。
- 转换结果可播放、编辑标签、删除或继续同步到 iPod。

能否处理特定加密文件取决于文件完整性、密钥和本地解码器。本项目不保证所有受保护
内容均可转换，也不会绕过账号权限或数字版权保护。

## iPod 支持范围

重点支持 **iPod Classic 6th / 7th Gen**，包括 HASH58 数据库签名。其它 iPod 型号会
先执行能力检测；未经真机验证的型号可能只开放部分功能。

首次进行写入操作前，请备份完整的 `iPod_Control` 目录。导入、删除、数据库重建或
签名期间不要拔出设备，应使用应用左下角的“弹出 iPod”或系统安全弹出功能。

## 安装与使用

### macOS

1. 解压 `iPod-Playlist-Sync-macOS-0.4.1-Universal.zip`。
2. 打开 `iPod Playlist Sync.app`。
3. 如果系统阻止首次启动，请在 Finder 中右键应用并选择“打开”，或前往
   “系统设置 → 隐私与安全性”允许打开。

当前本地发行包使用 ad-hoc 签名，未经过 Apple notarization。公开分发时应使用自己的
Developer ID 证书重新签名并进行公证。

### Windows

1. 解压 `iPod-Playlist-Sync-v0.4.1-windows-x64.zip`，不要直接在压缩包内运行。
2. 双击 `ipod_manager.exe`。
3. 插入 iPod 后，等待设备出现在文件资源管理器和应用顶部状态栏中。

本次 Windows 0.4.1 包已使用 Windows 10/11 与 Visual Studio C++ 原生工具链构建。
Windows 11 ARM 设备可通过系统自带的 x64 仿真运行 x64 安装包；当前不提供原生
ARM64 或 32 位 x86 版本。

### 基本流程

1. 启动应用并连接 iPod。
2. 在“账号”中登录需要使用的音乐平台；只管理本地文件时无需登录。
3. 在“歌单”“iPod 音乐管理”“iPod 相册”或“格式转换”中执行操作。
4. 在“进度”中查看下载、导入、转换、数据库重建和签名状态。
5. 所有写入任务完成后，使用“弹出 iPod”安全弹出设备。

## 数据目录与迁移

应用包名为 `com.xiaye.ipod-playlist-sync`。数据通常保存在：

- macOS：`~/Library/Application Support/com.xiaye.ipod-playlist-sync/data/`
- Windows：`%APPDATA%\com.xiaye.ipod-playlist-sync\data\`

网易云音乐使用 `.ncm/`，QQ 音乐使用 `.qqmusic/`，两者不会共用账号状态或歌曲缓存。
应用检测到旧包名 `com.cle2333.ipod-playlist-sync` 或 Windows 旧目录
`com.example\ipod_manager` 时，会询问是否迁移数据。也可以在“设置 → 主界面设置 →
数据转移”中手动迁移或删除旧数据。

## 从源码运行

开发环境需要：

- Python 3.11 或更高版本及 [uv](https://docs.astral.sh/uv/)
- Flutter SDK
- macOS：Xcode；发行构建固定使用 Flutter 3.35.7
- Windows：Visual Studio 2022，并安装“使用 C++ 的桌面开发”工作负载

安装后端依赖并运行环境检查：

```bash
uv sync
uv run ipod doctor
```

运行桌面端：

```bash
cd app
flutter pub get
flutter run -d macos
# Windows 上使用：flutter run -d windows
```

桌面发行版默认使用进程内嵌后端。开发时若需单独运行后端，可使用：

```bash
uv run ipod-web
cd app
IPOD_MANAGER_EXTERNAL_BACKEND=1 flutter run -d macos
```

## 构建发行版

### macOS Universal

必须在安装了 Xcode 和 Flutter 3.35.7 的 macOS 主机上执行：

```bash
env -u PYTHONPATH uv run python3.11 tools/build_macos_release.py --arch universal
```

构建器会检查应用包内原生二进制是否同时包含 `arm64` 和 `x86_64`，并确认每个
Mach-O 的最低系统版本不高于 macOS 11，完成签名验证后输出：

```text
dist/iPod-Playlist-Sync-macOS-0.4.1-Universal.zip
```

### Windows x64

必须在 Windows 10/11 x64 和 Visual Studio C++ 工具链中执行：

```powershell
uv run python tools/build_windows_release.py --arch x64
uv run python tools/package_release.py --version 0.4.1 --arch x64 --skip-build
```

详细构建和真机验收步骤见 [release/打包说明.md](release/打包说明.md)。

### 源码包

```bash
uv run python tools/package_source.py --version 0.4.1
uv run python tools/package_source.py --version 0.4.1 --include-release-artifacts
```

源码归档会排除账号数据库、登录态、歌曲缓存、虚拟环境、本机构建缓存、Pods、旧发行包
和其它生成文件。第二条命令生成 `with-Releases` 完整包，并在归档中的 `dist/` 和
`release/` 目录附带当前版本的 macOS Universal 与 Windows x64 发行包。

## 测试

```bash
uv run pytest
uv run ruff check src tests tools

cd app
flutter analyze
flutter test
```

自动化后端测试使用临时目录中的虚拟 iPod，不会写入真实设备。Windows 发行包已完成
打包和功能测试；不同 iPod 型号、固件和磁盘状态仍应按照备份、彩排、真机验收的顺序
进行验证。

## 项目结构

```text
src/iopenpod/   iTunesDB、ArtworkDB、HASH58 和设备读写内核
src/ipod_cli/   设备操作、媒体标签、格式转换及平台同步逻辑
src/ipod_web/   FastAPI 路由、设备状态和串行任务队列
app/            Flutter 桌面端及嵌入式后端入口
tests/          Python 后端和虚拟设备测试
app/test/       Flutter 界面与交互测试
tools/          构建、打包、迁移和发行版验证脚本
docs/           iPod 数据库、签名及同步流程文档
```

## 与原项目的关系

上游项目提供了网易云音乐歌单同步、iPod Classic 管理、iTunesDB/ArtworkDB 写入和
HASH58 签名等核心基础。本项目在其上继续增加：

- macOS 与 Windows 桌面发行版和完整图形界面；
- QQ 音乐平台隔离、账号管理、搜索和下载流程；
- 本地音乐、照片、视频、个人信息和设备设置管理；
- 媒体标签、封面、歌词编辑以及格式转换；
- 串行任务队列、可取消操作、扫描缓存和机械硬盘低负载策略；
- 数据迁移、发行包自检和干净源码归档。

第三方组件及许可证见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。本项目和上游
项目的许可证见 [LICENSE](LICENSE)。版本变化见 [CHANGELOG.md](CHANGELOG.md)。

## 免责声明

本项目仅供学习、个人技术研究和管理自有设备使用。软件不保证兼容所有 iPod 型号、
固件、文件系统、音乐平台账号权限或加密媒体。因数据库写入、文件损坏、设备老化、
平台限制、操作系统更新或使用本软件造成的数据损失，由使用者自行承担。

在修改 iPod 内容之前，请始终保留可恢复的完整备份。
