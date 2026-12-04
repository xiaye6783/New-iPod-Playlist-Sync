import 'dart:io';

import 'package:flutter/services.dart';

/// Keeps the native desktop frame title in sync with Flutter's locale.
/// Other platforms simply ignore the channel (their window managers own the title).
class WindowTitleService {
  static const _channel = MethodChannel('com.ipodplaylistsync/window');

  static Future<void> setTitle(String title) async {
    if (!Platform.isWindows) return;
    try {
      await _channel.invokeMethod<void>('setTitle', {'title': title});
    } on MissingPluginException {
      // Allows tests and non-runner hosts to use the same Flutter code.
    } on PlatformException {
      // A closing native window may race the final locale update.
    }
  }
}
