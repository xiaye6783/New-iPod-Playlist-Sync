# ipod_manager

iPod Classic 音乐管理与网易云同步工具，支持 Windows 和 macOS 桌面端。

## macOS

在安装 Flutter 和 Xcode 后执行：

```bash
flutter pub get
flutter run -d macos
flutter build macos --release
```

macOS 的文件选择和 Finder 定位功能使用系统原生 `osascript` / `open` 命令，
不依赖 Windows PowerShell 或 Explorer。

## Getting Started

This project is a starting point for a Flutter application.

A few resources to get you started if this is your first Flutter project:

- [Learn Flutter](https://docs.flutter.dev/get-started/learn-flutter)
- [Write your first Flutter app](https://docs.flutter.dev/get-started/codelab)
- [Flutter learning resources](https://docs.flutter.dev/reference/learning-resources)

For help getting started with Flutter development, view the
[online documentation](https://docs.flutter.dev/), which offers tutorials,
samples, guidance on mobile development, and a full API reference.
