# iPod-Playlist-Sync v0.4.0

`v0.4.0` 是一次面向 macOS 和 Windows 的完整桌面发行版更新。本版本在原项目的
iPod 数据库、ArtworkDB、HASH58 签名和网易云音乐同步能力上，补充了 QQ 音乐、
iPod 照片与视频管理、歌曲信息编辑、格式转换、个人信息管理、任务队列和低负载设备
读写等功能。

## 下载哪个文件

| 文件 | 适用系统 | 说明 |
| --- | --- | --- |
| `iPod-Playlist-Sync-macOS-Universal.zip` | macOS 11 Big Sur 或更高 | Universal App，同时支持 Intel 与 Apple Silicon |
| `iPod-Playlist-Sync-v0.4.0-windows-x64.zip` | Windows 10/11 64 位 | x64 发行包；Windows 11 ARM 可通过系统 x64 仿真运行 |
| `iPod-Playlist-Sync-Source-0.4.0.zip` | 开发者 | 已清理账号数据、缓存、虚拟环境和构建产物的完整源码 |

Windows 7/8.1、Windows 32 位和原生 Windows ARM64 暂不支持。

## 主要更新

### iPod 音乐管理

- 支持拖拽和批量选择本地歌曲导入 iPod。
- 支持查看、搜索、播放、暂停和批量删除设备内歌曲。
- 支持新建、改名和删除播放列表，以及向播放列表添加或移除歌曲。
- 新增歌曲编辑，可修改封面、标题、艺人、专辑、发行日期和歌词。
- 支持拖入 `.lrc` 歌词；MP3 使用 ID3v2.3，并按 iTunes 兼容方式保存歌词。
- 导入前检查内容摘要和同名文件冲突，可选择替换或跳过。
- 数据库写入失败时自动回滚本次文件和标签修改，减少半完成写入与孤儿文件。

### iPod 相册与个人信息

- 新增“iPod 相册”，照片和视频分栏管理。
- 支持照片、视频拖拽导入、预览、打开、多选和批量删除。
- 根据 iPod 型号检测照片与视频能力，不支持时会停用操作并显示原因。
- “iPod 设置”新增型号、序列号、固件、电量、磁盘格式、总容量和可用容量信息。
- 支持修改设备名称和安全弹出 iPod。
- 支持管理通讯录、日历、待办事项和 `Notes` 备忘录，可编辑文件名和已有内容。
- 改进中文、英文、日文、韩文等文本的保存编码。

### 网易云音乐与 QQ 音乐

- 新增 QQ 音乐账号、歌单、收藏、搜索、下载和同步流程。
- 网易云音乐与 QQ 音乐的账号、登录状态、歌单、缓存和下载记录完全隔离。
- 新增独立“账号”菜单，集中管理各平台登录状态。
- 仅下载当前账号有权访问的完整歌曲；会员或购买权限不足时显示明确提示。
- 修复 QQ 音乐下载链接获取失败、CDN HTTP 504 和权限错误提示不准确的问题。
- 修复关闭网易云音乐或 QQ 音乐二维码弹窗后，登录轮询继续占用后台任务的问题。
- 应用退出时会取消仍在等待的扫码登录任务，不再遗留后台进程。

### 格式转换与媒体编辑

- 支持将常见音频和视频输入转换为 MP3 或 WAV。
- 支持识别 NCM、MGG、MFLAC、KGG、KGM 和 KGMA 等媒体容器。
- 修复 NCM 等文件被直接交给 FFmpeg 导致“Invalid data”错误的问题。
- 转换后的歌曲可播放、暂停、编辑标签、批量删除或同步到 iPod。
- 下载、导入、同步和格式转换统一在“进度”菜单显示阶段、进度和失败原因。

> 加密媒体能否转换取决于文件完整性、合法可用的本地密钥和解码器。本项目不会绕过
> 账号权限或数字版权保护，也不保证所有受保护文件都能转换。

### 性能、稳定性与设备安全

- iPod 读写改为全局串行任务队列，避免多个操作同时访问机械硬盘。
- 插入设备后执行一次扫描，仅在导入、删除或内容变化后刷新设备统计。
- 播放 iPod 媒体时使用临时缓存和受控读取，减少频繁寻道和设备卡顿。
- 导入、删除、数据库重建和签名采用分块、限速和低负载写入策略。
- 可在“iPod 设置”中取消等待中的任务，并改进运行中任务的取消处理。
- 修复连接设备时偶发后端响应超时、状态扫描阻塞和应用卡死的问题。
- 修复设备已弹出但应用仍显示失败或继续提示“请勿拔出”的问题。
- 弹出期间暂停扫描，并按真实挂载状态确认设备是否已经安全弹出。

### 桌面体验与数据迁移

- 窗口尺寸调整为 `1130 × 715`。
- macOS 支持 `Command+W` 隐藏窗口；点击窗口红色关闭按钮退出应用。
- 顶部状态栏精简为 iPod 连接状态和已登录账号状态。
- macOS 和 Windows 使用统一的新应用图标和包名 `com.xiaye.ipod-playlist-sync`。
- 新增默认主界面选择、多平台统一同步设置和“关于应用”。
- 支持从旧包名 `com.cle2333.ipod-playlist-sync` 迁移数据。
- Windows 同时识别旧目录 `com.example\ipod_manager`，可迁移或删除旧数据。
- macOS 提示使用 Finder、Music 等系统语境；Windows 提示使用文件资源管理器、
  iTunes 或 Apple Devices 语境。

## 安装说明

### macOS

1. 下载并解压 `iPod-Playlist-Sync-macOS-Universal.zip`。
2. 打开 `iPod Playlist Sync.app`。
3. 如果 macOS 阻止首次启动，请在 Finder 中右键应用并选择“打开”，或前往
   “系统设置 → 隐私与安全性”允许打开。

macOS 发行包最低需要 **macOS 11 Big Sur**。该压缩包使用 ad-hoc 签名，未经过
Apple notarization。

### Windows

1. 下载并完整解压 `iPod-Playlist-Sync-v0.4.0-windows-x64.zip`。
2. 双击 `ipod_manager.exe`，不要直接在压缩包中运行。
3. 插入 iPod 后，等待设备出现在文件资源管理器和应用顶部状态栏中。

Windows x64 发行包已经完成打包和功能测试，支持 Windows 10/11 64 位。

## 升级与数据迁移

应用首次启动时会检测旧版数据目录，并询问是否迁移。也可以前往：

`设置 → 主界面设置 → 数据转移`

手动迁移或删除旧数据。迁移前建议备份以下目录：

- macOS：`~/Library/Application Support/com.xiaye.ipod-playlist-sync/data/`
- Windows：`%APPDATA%\com.xiaye.ipod-playlist-sync\data\`

网易云音乐使用 `.ncm/`，QQ 音乐使用 `.qqmusic/`。请勿将这些账号数据库和登录态
上传到 GitHub Issue 或公开分享。

## iPod 支持与注意事项

本版本重点支持 **iPod Classic 6th / 7th Gen**，包括 HASH58 数据库签名。其它型号会
先执行能力检测，可能只开放部分功能。

在首次导入、删除或编辑歌曲前，请备份完整的 `iPod_Control` 目录。数据库重建、签名
或文件写入期间不要拔出设备，任务完成后请使用应用内“弹出 iPod”或系统安全弹出功能。

## 验证情况

- macOS Universal App 已验证 `arm64` 和 `x86_64` 架构及应用签名。
- Windows 10/11 x64 发行包已完成打包和功能测试。
- Python 后端、虚拟 iPod 写入流程、Flutter 界面测试和静态分析均已通过。
- 自动化测试使用虚拟设备；不同 iPod 型号、固件和硬盘状态仍建议先备份再进行真机写入。

## 文件校验

```text
d93df8609ab331b3476d03acacdbe9b2c2aa40d141dc11f289f763216bb3c85d  iPod-Playlist-Sync-macOS-Universal.zip
e0089cc049c4f6ebacb20a2c6b3a935f29c6ec39fda663082b429fc7433a071e  iPod-Playlist-Sync-v0.4.0-windows-x64.zip
46925956bdecedb3428a0a4039cfaf7684e14abf63c2b329f66aaa0e3b74622c  iPod-Playlist-Sync-Source-0.4.0.zip
```

macOS 和 Linux 可使用：

```bash
shasum -a 256 <文件名>
```

Windows PowerShell 可使用：

```powershell
Get-FileHash <文件名> -Algorithm SHA256
```

## 开源说明

本项目基于 [Cle2333/iPod-Playlist-Sync](https://github.com/Cle2333/iPod-Playlist-Sync)
继续开发，并使用了 iOpenPod、NeteaseCloudMusicApi、QQMusicApi、Flutter、FastAPI、
FFmpeg 等开源项目。许可证及第三方声明请查看仓库中的 `LICENSE` 和
`THIRD_PARTY_NOTICES.md`。

本项目仅供学习、个人技术研究和管理自有设备使用，不提供或分发音乐内容。使用前请
确认相关内容的合法使用权，并自行承担设备写入、数据损坏、平台限制和系统更新带来的
风险。
