/// 桌面应用数据迁移与本地界面偏好。
///
/// 新 bundle identifier 会让 macOS 使用新的 Application Support 目录。
/// 迁移始终采用“只复制缺失文件”的策略：旧目录保留，已有的新文件不覆盖。
library;

import 'dart:convert';
import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';

const String kCurrentBundleIdentifier = 'com.xiaye.ipod-playlist-sync';
const String kPreviousBundleIdentifier = 'com.cle2333.ipod-playlist-sync';
const String kPreviousWindowsCompany = 'com.example';
const String kPreviousWindowsProduct = 'ipod_manager';

class AppDataMigrationInfo {
  const AppDataMigrationInfo({required this.sources, required this.target});

  final List<Directory> sources;
  final Directory target;

  Directory? get source => sources.isEmpty ? null : sources.first;
  bool get available => sources.any((source) => source.existsSync());
  String get sourcePaths => sources.map((source) => source.path).join('\n');
}

class MigrationResult {
  const MigrationResult({required this.files, required this.skipped});

  final int files;
  final int skipped;

  String get message => files == 0
      ? '没有需要转移的新文件（已有文件不会覆盖）。'
      : '已转移 $files 个文件，跳过 $skipped 个已存在文件。旧数据仍保留。';
}

class AppDataMigration {
  static const _preferencesName = 'app_preferences.json';
  static const _migrationStateName = '.migration-state.json';

  Future<Directory> targetDataDirectory() async {
    final support = await getApplicationSupportDirectory();
    final directory = Directory(path.join(support.path, 'data'));
    await directory.create(recursive: true);
    return directory;
  }

  Future<AppDataMigrationInfo> inspect() async {
    final targetData = await targetDataDirectory();
    final oldData = _legacyDataDirectories()
        .where((source) {
          if (!source.existsSync()) return false;
          return !_samePath(source.path, targetData.path);
        })
        .toList(growable: false);
    return AppDataMigrationInfo(sources: oldData, target: targetData);
  }

  List<Directory> _legacyDataDirectories() {
    if (Platform.isMacOS) {
      final home = Platform.environment['HOME'];
      if (home == null || home.trim().isEmpty) return const <Directory>[];
      return <Directory>[
        Directory(
          path.join(
            home,
            'Library',
            'Application Support',
            kPreviousBundleIdentifier,
            'data',
          ),
        ),
      ];
    }
    if (Platform.isWindows) {
      final roaming = Platform.environment['APPDATA'];
      if (roaming == null || roaming.trim().isEmpty) {
        return const <Directory>[];
      }
      return <Directory>[
        // v0.4.0 Windows runner 的模板元数据产生了这个两层目录。
        Directory(
          path.join(
            roaming,
            kPreviousWindowsCompany,
            kPreviousWindowsProduct,
            'data',
          ),
        ),
        Directory(path.join(roaming, kPreviousBundleIdentifier, 'data')),
      ];
    }
    return const <Directory>[];
  }

  Future<bool> shouldSuppressPrompt(Directory target) async {
    final state = await _readJson(
      File(path.join(target.path, _migrationStateName)),
    );
    return state['suppress_prompt'] == true;
  }

  Future<void> setSuppressPrompt(Directory target, bool value) async {
    await _writeJson(File(path.join(target.path, _migrationStateName)), {
      'suppress_prompt': value,
    });
  }

  Future<MigrationResult> transfer(AppDataMigrationInfo info) async {
    final sources = info.sources.where((source) => source.existsSync());
    if (sources.isEmpty) {
      return const MigrationResult(files: 0, skipped: 0);
    }
    await info.target.create(recursive: true);
    var files = 0;
    var skipped = 0;
    for (final source in sources) {
      await for (final entity in source.list(
        recursive: true,
        followLinks: false,
      )) {
        final relative = path.relative(entity.path, from: source.path);
        final destination = File(path.join(info.target.path, relative));
        if (entity is Directory) {
          await Directory(destination.path).create(recursive: true);
          continue;
        }
        if (entity is! File) continue;
        if (await destination.exists()) {
          skipped++;
          continue;
        }
        await destination.parent.create(recursive: true);
        await entity.copy(destination.path);
        files++;
      }
    }
    return MigrationResult(files: files, skipped: skipped);
  }

  /// 删除已识别的旧 data 目录，不触碰当前包名的数据目录。
  Future<void> deleteOldData(AppDataMigrationInfo info) async {
    final allowed = _legacyDataDirectories()
        .map((source) => _pathKey(source.absolute.path))
        .toSet();
    for (final source in info.sources) {
      if (!source.existsSync()) continue;
      if (!allowed.contains(_pathKey(source.absolute.path)) ||
          _samePath(source.path, info.target.path)) {
        throw StateError('旧数据目录路径不符合预期，已取消删除。');
      }
      await source.delete(recursive: true);
    }
  }

  String _pathKey(String value) {
    final normalized = path.normalize(path.absolute(value));
    return Platform.isWindows ? normalized.toLowerCase() : normalized;
  }

  bool _samePath(String first, String second) =>
      _pathKey(first) == _pathKey(second);

  Future<Map<String, dynamic>> readPreferences() async {
    final target = await targetDataDirectory();
    return _readJson(File(path.join(target.path, _preferencesName)));
  }

  Future<void> writePreferences(Map<String, dynamic> preferences) async {
    final target = await targetDataDirectory();
    await _writeJson(
      File(path.join(target.path, _preferencesName)),
      preferences,
    );
  }

  Future<Map<String, dynamic>> _readJson(File file) async {
    if (!await file.exists()) return <String, dynamic>{};
    try {
      final decoded = jsonDecode(await file.readAsString());
      return decoded is Map<String, dynamic> ? decoded : <String, dynamic>{};
    } catch (_) {
      return <String, dynamic>{};
    }
  }

  Future<void> _writeJson(File file, Map<String, dynamic> value) async {
    await file.parent.create(recursive: true);
    await file.writeAsString(const JsonEncoder.withIndent('  ').convert(value));
  }
}
