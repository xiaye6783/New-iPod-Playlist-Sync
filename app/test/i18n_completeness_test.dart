import 'package:flutter_test/flutter_test.dart';

import 'package:ipod_manager/l10n/app_localizations.dart';

Set<String> _placeholders(String value) => RegExp(
  r'\{([A-Za-z][A-Za-z0-9_]*)\}',
).allMatches(value).map((match) => match.group(1)!).toSet();

void main() {
  test('五种语言的正式翻译键和占位符完全一致', () {
    final base = AppLocalizations.formalTranslationsFor('zh_CN');
    expect(base, isNotEmpty);
    for (final language in AppLanguage.values) {
      final translations = AppLocalizations.formalTranslationsFor(
        language.code,
      );
      expect(
        translations.keys.toSet(),
        base.keys.toSet(),
        reason: '${language.code} 的正式翻译键不完整',
      );
      for (final key in base.keys) {
        expect(
          _placeholders(translations[key]!),
          _placeholders(base[key]!),
          reason: '${language.code}: $key 的占位符不一致',
        );
      }
    }
  });

  test('正式动态翻译不会留下未替换占位符', () {
    const values = <String, Object>{
      'count': 7,
      'title': '用户任务',
      'name': '用户歌单',
      'old': '旧名称',
      'kind': 'contacts',
      'format': 'ALAC',
      'size': 128,
      'scope': '用户选择范围',
      'space': '12 GB',
      'total': 12,
      'note': '后端说明',
      'what': '歌名',
      'text': '用户歌曲名',
      'page': 2,
      'pages': 4,
      'filtered': 9,
    };
    for (final language in AppLanguage.values) {
      final l10n = AppLocalizations(language);
      final translations = AppLocalizations.formalTranslationsFor(
        language.code,
      );
      for (final key in translations.keys) {
        expect(
          _placeholders(l10n.text(key, values)),
          isEmpty,
          reason: '${language.code}: $key',
        );
      }
    }
  });

  test('任务标题翻译保留用户自定义内容，旧任务回退原文', () {
    const playlistName = '我的 Mix 日本語 2026';
    for (final language in AppLanguage.values) {
      final l10n = AppLocalizations(language);
      final translated = l10n.localizedJobTitle(
        raw: '读取歌单「$playlistName」曲目',
        key: 'jobTitlePlaylistTracks',
        args: const {'name': playlistName},
      );
      expect(translated, contains(playlistName));
      expect(
        l10n.localizedJobTitle(raw: '来自旧版本的自定义任务', key: ''),
        '来自旧版本的自定义任务',
      );
    }
  });

  test('旧版中文任务记录可按五种语言重新本地化', () {
    const samples = <String>[
      '转换 1 个文件为 WAV',
      '转换 12 个文件为 MP3',
      '删除 12 个转换文件',
      '扫码登录',
      '网易云音乐扫码登录',
      'QQ 音乐扫码登录',
    ];
    for (final language in AppLanguage.values) {
      final l10n = AppLocalizations(language);
      for (final raw in samples) {
        final translated = l10n.localizedJobTitle(raw: raw, key: '');
        if (language == AppLanguage.simplifiedChinese) {
          expect(translated, isNotEmpty, reason: raw);
        } else {
          expect(translated, isNot(raw), reason: '${language.code}: $raw');
        }
      }
    }
  });

  test('任务、阶段和歌曲状态在五种语言中都有正式文本', () {
    const keys = <String>[
      'jobStateQueued',
      'jobStateRunning',
      'jobStateDone',
      'jobStateFailed',
      'jobStateCancelled',
      'jobItemDownloaded',
      'jobItemDownloading',
      'jobItemWaiting',
      'songLocalAvailable',
      'songLocalMissing',
      'songDeviceAvailable',
      'songDeviceMissing',
      'songDeviceUnknown',
      'jobStageRecheckDevice',
      'jobStageDeleteOrphans',
      'jobStageDeleteTempFiles',
      'jobStageRebuildDatabase',
      'jobStageReplaceConflicts',
      'jobStageImportDeviceContent',
      'jobStageWriteIpod',
      'jobStageReadLocalFiles',
    ];
    for (final language in AppLanguage.values) {
      final l10n = AppLocalizations(language);
      for (final key in keys) {
        expect(l10n.text(key), isNot(key), reason: '${language.code}: $key');
      }
    }
  });
}
