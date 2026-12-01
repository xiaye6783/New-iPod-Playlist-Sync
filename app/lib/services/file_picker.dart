/// 选文件：用系统自带的原生对话框。
///
/// Windows 使用 PowerShell，macOS 使用系统 `osascript` 对话框。
library;

import 'dart:convert';
import 'dart:io';

/// 音频扩展名。和后端能认的格式保持一致。
const List<String> kAudioExtensions = <String>[
  'mp3',
  'm4a',
  'aac',
  'flac',
  'wav',
  'ogg',
  'wma',
  'aiff',
  'alac',
];

class FilePickerService {
  Future<List<String>> pickConvertibleFiles() async {
    if (!Platform.isMacOS) return pickAudioFiles();
    return _pickOnMacOS(
      prompt: '选择要转换的音频或视频文件',
      types: const <String>['public.audio', 'public.movie', 'public.data'],
    );
  }

  Future<List<String>> pickDeviceContentFiles(String kind) async {
    if (!Platform.isMacOS) return pickAudioFiles();
    final extension = switch (kind) {
      'contacts' => 'vcf',
      'notes' => 'txt',
      _ => 'ics',
    };
    return _pickOnMacOS(prompt: '选择要导入 iPod 的文件', types: <String>[extension]);
  }

  /// 弹出原生多选对话框，返回选中的文件路径（取消则返回空列表）。
  Future<List<String>> pickAudioFiles() async {
    if (Platform.isMacOS) {
      return _pickOnMacOS(
        prompt: '选择要导入 iPod 的音乐文件',
        types: const <String>['public.audio'],
      );
    }
    if (!Platform.isWindows) {
      throw const FilePickException('目前只支持在 Windows 和 macOS 上选文件');
    }

    final script = File(
      '${Directory.systemTemp.path}${Platform.pathSeparator}'
      'ipod_manager_pick_${DateTime.now().microsecondsSinceEpoch}.ps1',
    );

    const body = r'''
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Multiselect = $true
$dialog.Title = '选择要导入 iPod 的音乐文件'
$dialog.Filter = '音频文件|*.mp3;*.m4a;*.aac;*.flac;*.wav;*.ogg;*.wma;*.aiff|所有文件|*.*'
$dialog.RestoreDirectory = $true
if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
  foreach ($name in $dialog.FileNames) { Write-Output $name }
}
''';

    try {
      // **带 BOM 写**：Windows PowerShell 5.1 按 ANSI 读 .ps1，
      // 脚本里的中文会把引号配对弄坏，直接语法错误。BOM 是唯一可靠的标记。
      await script.writeAsString('\uFEFF$body', encoding: utf8);

      final result = await Process.run('powershell.exe', <String>[
        '-NoProfile',
        '-STA', // 窗体对话框必须是 STA 线程，不加会直接抛
        '-ExecutionPolicy', 'Bypass',
        '-File', script.path,
      ], runInShell: false);

      if (result.exitCode != 0) {
        throw FilePickException('打开文件对话框失败：${_tail(result.stderr.toString())}');
      }

      return result.stdout
          .toString()
          .split(RegExp(r'\r?\n'))
          .map((line) => line.trim())
          .where((line) => line.isNotEmpty)
          .toList();
    } finally {
      // 临时脚本不该留在 temp 里
      try {
        if (await script.exists()) await script.delete();
      } catch (_) {
        // 删不掉无所谓，系统会清 temp
      }
    }
  }

  Future<List<String>> pickMediaFiles({required String kind}) async {
    if (!Platform.isMacOS) return pickAudioFiles();
    final label = kind == 'video' ? '视频' : '照片';
    final type = kind == 'video' ? 'public.movie' : 'public.image';
    final script =
        '''
try
set chosenFiles to choose file with multiple selections allowed ¬
  with prompt "选择要导入 iPod 的$label" ¬
  of type {"$type"}
set output to ""
repeat with selectedFile in chosenFiles
set output to output & POSIX path of selectedFile & linefeed
end repeat
return output
on error number -128
return ""
end try
''';
    final result = await Process.run('osascript', <String>['-e', script]);
    if (result.exitCode != 0) {
      throw FilePickException('打开文件对话框失败：${_tail(result.stderr.toString())}');
    }
    return result.stdout
        .toString()
        .split(RegExp(r'\r?\n'))
        .map((line) => line.trim())
        .where((line) => line.isNotEmpty)
        .toList();
  }

  Future<List<String>> pickImageFiles() async {
    if (!Platform.isMacOS) return <String>[];
    return _pickOnMacOS(
      prompt: '选择歌曲封面',
      types: const <String>['public.image'],
    );
  }

  Future<List<String>> _pickOnMacOS({
    required String prompt,
    required List<String> types,
  }) async {
    final appleTypes = types.map((type) => '"$type"').join(', ');
    final script =
        '''
try
set chosenFiles to choose file with multiple selections allowed ¬
  with prompt "$prompt" ¬
  of type {$appleTypes}
set output to ""
repeat with selectedFile in chosenFiles
  set output to output & POSIX path of selectedFile & linefeed
end repeat
return output
on error number -128
  return ""
end try
''';
    try {
      final result = await Process.run('osascript', <String>['-e', script]);
      if (result.exitCode != 0) {
        final error = result.stderr.toString();
        throw FilePickException('打开文件对话框失败：${_tail(error)}');
      }
      return result.stdout
          .toString()
          .split(RegExp(r'\r?\n'))
          .map((line) => line.trim())
          .where((line) => line.isNotEmpty)
          .toList();
    } catch (error) {
      if (error is FilePickException) rethrow;
      throw FilePickException('打开文件对话框失败：$error');
    }
  }

  static String _tail(String text) {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return '（没有错误输出）';
    final lines = trimmed.split(RegExp(r'\r?\n'));
    return lines.length <= 3
        ? trimmed
        : lines.sublist(lines.length - 3).join(' ');
  }
}

class FilePickException implements Exception {
  const FilePickException(this.message);

  final String message;

  @override
  String toString() => message;
}
