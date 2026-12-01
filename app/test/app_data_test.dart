import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import 'package:ipod_manager/services/app_data.dart';

void main() {
  group('旧版本数据迁移', () {
    late Directory sandbox;

    setUp(() async {
      sandbox = await Directory.systemTemp.createTemp('ipod-data-migration-');
    });

    tearDown(() async {
      if (await sandbox.exists()) {
        await sandbox.delete(recursive: true);
      }
    });

    test('会依次合并多个旧目录且不覆盖当前数据', () async {
      final first = Directory('${sandbox.path}${Platform.pathSeparator}first');
      final second = Directory(
        '${sandbox.path}${Platform.pathSeparator}second',
      );
      final target = Directory(
        '${sandbox.path}${Platform.pathSeparator}target',
      );
      await first.create();
      await second.create();
      await target.create();

      await File('${first.path}${Platform.pathSeparator}account.json')
          .writeAsString('first');
      await File('${first.path}${Platform.pathSeparator}first-only.txt')
          .writeAsString('one');
      await File('${second.path}${Platform.pathSeparator}account.json')
          .writeAsString('second');
      await File('${second.path}${Platform.pathSeparator}second-only.txt')
          .writeAsString('two');
      await File('${target.path}${Platform.pathSeparator}account.json')
          .writeAsString('current');

      final info = AppDataMigrationInfo(
        sources: <Directory>[first, second],
        target: target,
      );
      final result = await AppDataMigration().transfer(info);

      expect(result.files, 2);
      expect(result.skipped, 2);
      expect(
        await File('${target.path}${Platform.pathSeparator}account.json')
            .readAsString(),
        'current',
      );
      expect(
        await File('${target.path}${Platform.pathSeparator}first-only.txt')
            .readAsString(),
        'one',
      );
      expect(
        await File('${target.path}${Platform.pathSeparator}second-only.txt')
            .readAsString(),
        'two',
      );
      expect(info.sourcePaths, '${first.path}\n${second.path}');
    });
  });
}
