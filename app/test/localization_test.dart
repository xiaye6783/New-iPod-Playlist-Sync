import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:ipod_manager/api/client.dart';
import 'package:ipod_manager/l10n/app_localizations.dart';
import 'package:ipod_manager/pages/settings_page.dart';
import 'package:ipod_manager/services/backend.dart';
import 'package:ipod_manager/state/app_state.dart';
import 'package:ipod_manager/theme.dart';

void main() {
  test('系统语言映射覆盖简繁中、英语、日语和韩语', () {
    expect(
      AppLanguage.fromLocale(const Locale('zh', 'CN')),
      AppLanguage.simplifiedChinese,
    );
    expect(
      AppLanguage.fromLocale(const Locale('zh', 'TW')),
      AppLanguage.traditionalChinese,
    );
    expect(
      AppLanguage.fromLocale(
        const Locale.fromSubtags(languageCode: 'zh', scriptCode: 'Hant'),
      ),
      AppLanguage.traditionalChinese,
    );
    expect(AppLanguage.fromLocale(const Locale('en')), AppLanguage.english);
    expect(AppLanguage.fromLocale(const Locale('ja')), AppLanguage.japanese);
    expect(AppLanguage.fromLocale(const Locale('ko')), AppLanguage.korean);
  });

  test('语言选择器始终使用语言自身名称', () {
    expect(AppLanguage.values.map((language) => language.nativeName), <String>[
      '简体中文',
      '繁體中文',
      'English',
      '日本語',
      '한국어',
    ]);
  });

  test('五种语言的核心界面键均有翻译，不返回键名', () {
    const keys = <String>[
      'account',
      'playlists',
      'conversion',
      'progress',
      'musicManagement',
      'photos',
      'ipodSettings',
      'settings',
      'language',
      'appearanceSubtitle',
      'play',
      'pause',
      'playFailed',
      'playlistSummary',
      'refreshStatus',
      'conversionSubtitle',
      'confirmConversion',
      'supportedFormats',
      'noConvertedFiles',
      'qrLoginTitle',
      'qrCodeUnavailable',
      'legacyDataFound',
      'backendStartFailed',
      'waitingBackendOutput',
    ];
    for (final language in AppLanguage.values) {
      final l10n = AppLocalizations(language);
      for (final key in keys) {
        expect(l10n.text(key), isNot(key), reason: '${language.code}: $key');
      }
    }
  });

  test('旧页面的表单、设备和设置文案随语言切换', () {
    const phrases = <String>[
      '歌名',
      '歌词（可拖入 .lrc 文件）',
      '搜索曲名 / 艺人 / 专辑',
      '设备身份、磁盘格式与存储空间',
      '任务队列',
      '通讯录、日历、待办事项和 Notes 备忘录',
      '多平台同步设置',
      '网易云音乐本地缓存',
      'QQ 音乐本地缓存',
      '数据转移',
      '后端日志',
      '自动滚动',
      '只看错误',
    ];
    for (final language in AppLanguage.values.skip(1)) {
      final l10n = AppLocalizations(language);
      for (final phrase in phrases) {
        expect(
          l10n.visible(phrase),
          isNot(phrase),
          reason: '${language.code}: $phrase',
        );
      }
    }
  });

  test('非简中语言完整覆盖设置与 iPod 管理页面的重点文案', () {
    const keys = <String>[
      'qualityHint',
      'qualityStandard',
      'qualityVeryHigh',
      'qualityLossless',
      'secondsValue',
      'requestIntervalHint',
      'dataMigration',
      'dataMigrationSubtitle',
      'oldDataDetected',
      'oldDataNotDetected',
      'oldDataDetectedHint',
      'oldDataNotDetectedHint',
      'oldDataFolderMissing',
      'oldDataSourceMissing',
      'dataTransferFailed',
      'deleteOldDataTitle',
      'deleteOldDataBody',
      'deleteOldDataConfirm',
      'oldDataDeleted',
      'deleteOldDataFailed',
      'progressEmpty',
      'syncNoDownloadedItems',
      'jobNoItems',
      'jobWaitingForItems',
      'elapsedValue',
      'etaValue',
      'indeterminateProgressHint',
      'noProgressInfo',
      'queuedJobsHint',
      'jobFailed',
      'currentJob',
      'jobItemSummary',
      'diagnosticsHint',
      'durationSeconds',
      'durationMinutesSeconds',
      'durationHoursMinutes',
      'importMedia',
      'unsupportedMedia',
      'emptyMedia',
      'deleteCount',
      'deviceNotDetected',
      'storageUsedPercent',
      'cacheFileSummary',
      'cacheMismatchBody',
      'cacheConsistent',
      'jobHistoryEmpty',
      'jobLogFailed',
      'jobFailedTracks',
      'jobElapsed',
      'jobTrackSummary',
      'jobLogSummary',
      'jobNoLogs',
      'jobHistoryHint',
      'loadingJobLogs',
      'backendReadyEmbedded',
      'backendReady',
      'playlistListJob',
      'playUrlJob',
      'playlistListJobKind',
      'playUrlJobKind',
      'qqFullTrackPermissionError',
      'noEditablePlaylists',
      'aboutDescription',
      'aboutDisclaimerTitle',
      'aboutDisclaimerBody',
      'aboutIconSemantics',
      'backendTimeout',
      'deviceNotFoundTitle',
      'deviceNotFoundMacHint',
      'deviceNotFoundWindowsHint',
      'deviceNotFoundMac',
      'deviceNotFoundWindows',
      'diagnosticsSummary',
    ];
    const phrases = <String>[
      '进度',
      'iPod 音乐管理',
      'iPod 相册',
      'iPod 设置',
      '正在读取设置…',
      '正在统计缓存…',
      '正在读取 iPod 信息…',
      '正在读取 iPod 上的曲目…',
      '正在读取 iPod 上的歌单…',
      '正在读取歌单里的曲目…',
      '读不到曲目',
      '读不到歌单',
      'iPod 上还没有歌',
      '没有等待中的任务',
      '文件内容',
      '暂停播放',
      '播放视频',
      '打开照片',
      '下载到本地的文件；清掉不会影响 iPod 上已有的歌',
      '与网易云缓存分开保存；清掉不会影响 iPod 上已有的歌',
    ];
    const expectedQuality = <AppLanguage, String>{
      AppLanguage.traditionalChinese: '標準 (128k)',
      AppLanguage.english: 'Standard (128k)',
      AppLanguage.japanese: '標準 (128k)',
      AppLanguage.korean: '표준 (128k)',
    };
    for (final language in AppLanguage.values.skip(1)) {
      final l10n = AppLocalizations(language);
      for (final key in keys) {
        final translated = l10n.text(key, const {
          'value': '0.20',
          'seconds': 5,
          'minutes': 2,
          'hours': 1,
          'count': 3,
          'total': 4,
          'done': 3,
          'failed': 1,
          'media': 'Photos',
          'percent': '42.0',
          'files': 2,
          'records': 2,
          'size': '10 MB',
          'lines': 20,
          'jobs': 3,
          'duration': '5 sec',
          'error': 'example',
        });
        expect(translated, isNot(key), reason: '${language.code}: $key');
      }
      expect(
        l10n.text('qualityStandard'),
        expectedQuality[language],
        reason: '${language.code}: qualityStandard',
      );
      for (final phrase in phrases) {
        expect(
          l10n.visible(phrase),
          isNot(phrase),
          reason: '${language.code}: $phrase',
        );
      }
    }
  });

  test('已知动态后端提示会翻译，未知用户内容保持原样', () {
    const deviceError =
        '服务内部出错：DeviceNotFoundError: 没有找到 iPod。请确认数据线连接正常；也可以用 --ipod 指定挂载点';
    const timeout = '后端响应超时（/api/status）——它可能正忙。';
    const unknown = '銀河録.ncm /Users/test/Music/歌词确认版';
    for (final language in AppLanguage.values.skip(1)) {
      final l10n = AppLocalizations(language);
      expect(l10n.visible(deviceError), isNot(contains('请Confirm')));
      expect(l10n.visible(deviceError), isNot(contains('没有找到 iPod')));
      expect(l10n.visible(timeout), isNot(contains('后端响应超时')));
      expect(l10n.visible('2 小时 14 分'), isNot('2 小时 14 分'));
      expect(l10n.visible('读取歌单列表'), isNot(contains('读取歌单')));
      expect(
        l10n.visible('读取歌单「Favorites」曲目'),
        allOf(contains('Favorites'), isNot(contains('读取歌单'))),
      );
      expect(l10n.visible('playlists'), isNot('playlists'));
      expect(l10n.visible('play_url'), isNot('play_url'));
      expect(
        l10n.visible('获取「Favorites」在线播放地址'),
        allOf(contains('Favorites'), isNot(contains('获取'))),
      );
      expect(
        l10n.visible('RuntimeError：当前 QQ 音乐账号无完整歌曲权限（可能需要会员或购买）'),
        allOf(isNot(contains('RuntimeError')), isNot(contains('当前 QQ 音乐账号'))),
      );
      expect(l10n.visible('后端已就绪（内置）'), isNot(contains('后端已就绪')));
      expect(l10n.visible('未检测到 iPod\n请确认数据线连接正常'), isNot(contains('请确认')));
      expect(l10n.visible(unknown), unknown);
    }
    final english = const AppLocalizations(AppLanguage.english);
    expect(english.visible('已完成'), 'Completed');
    expect(english.visible('进行中'), 'In progress');
    expect(english.visible('读取歌单'), 'Load playlist');
    expect(english.visible('正在检查后端…'), 'Checking backend…');
  });

  test('英文设备连接提示不混入中文', () {
    const source =
        'No iPod was found. Check the cable, unlock the iPod, and make sure it appears under Locations in the Finder sidebar. If Finder\n'
        'or Music is syncing, wait for it to finish and try again. You can also specify a mount point such as /Volumes/IPOD.\n'
        '请确认数据线连接正常、iPod 已解锁，并能在 Finder 侧边栏的“位置”中看到它。';
    final localized = const AppLocalizations(
      AppLanguage.english,
    ).visible(source);

    expect(
      localized,
      'Check the cable, unlock the iPod, and make sure it appears under Locations in the Finder sidebar. If Finder or Music is syncing, wait for it to finish and try again. You can also specify a mount point such as /Volumes/IPOD.',
    );
    expect(
      const AppLocalizations(AppLanguage.english).deviceNotFoundTitle(),
      'iPod Not Found.',
    );
    expect(localized, isNot(contains('请确认')));
  });

  test('只有英文设备连接正文时仍使用独立短标题', () {
    const hint =
        'Check the cable, unlock the iPod, and make sure it appears under Locations in the Finder sidebar. If Finder or Music is syncing, wait for it to finish and try again. You can also specify a mount point such as /Volumes/IPOD.';

    expect(isDeviceNotFoundMessage(hint), isTrue);
    expect(
      const AppLocalizations(AppLanguage.english).deviceNotFoundTitle(),
      'iPod Not Found.',
    );
  });

  test('五种语言的设备未找到提示拆分为标题和平台说明', () {
    const expected = <AppLanguage, List<String>>{
      AppLanguage.simplifiedChinese: <String>[
        '未找到 iPod。',
        '请检查数据线、解锁 iPod，并确认它显示在 Finder 侧边栏的“位置”中。如果 Finder 或“音乐”正在同步，请等待完成后重试。也可以指定挂载点，例如 /Volumes/IPOD。',
        '请检查数据线、解锁 iPod，并确认它显示在文件资源管理器的“此电脑”中。如果 iTunes 或 Apple Devices 正在同步，请等待完成后重试。也可以指定驱动器，例如 D:\\。',
      ],
      AppLanguage.traditionalChinese: <String>[
        '找不到 iPod。',
        '請檢查連接線、解鎖 iPod，並確認它顯示在 Finder 側邊欄的「位置」中。若 Finder 或「音樂」正在同步，請等待完成後再試。也可以指定掛載點，例如 /Volumes/IPOD。',
        '請檢查連接線、解鎖 iPod，並確認它顯示在檔案總管的「本機」中。若 iTunes 或 Apple Devices 正在同步，請等待完成後再試。也可以指定磁碟機，例如 D:\\。',
      ],
      AppLanguage.english: <String>[
        'iPod Not Found.',
        'Check the cable, unlock the iPod, and make sure it appears under Locations in the Finder sidebar. If Finder or Music is syncing, wait for it to finish and try again. You can also specify a mount point such as /Volumes/IPOD.',
        'Check the cable, unlock the iPod, and make sure it appears under This PC in File Explorer. If iTunes or Apple Devices is syncing, wait for it to finish and try again. You can also specify a drive such as D:\\.',
      ],
      AppLanguage.japanese: <String>[
        'iPod が見つかりません。',
        'ケーブル接続と iPod のロック解除を確認し、Finder サイドバーの「場所」に表示されていることを確認してください。Finder または「ミュージック」が同期中の場合は、完了後に再試行してください。/Volumes/IPOD などのマウントポイントを指定することもできます。',
        'ケーブル接続と iPod のロック解除を確認し、エクスプローラーの「PC」に表示されていることを確認してください。iTunes または Apple Devices が同期中の場合は、完了後に再試行してください。D:\\ などのドライブを指定することもできます。',
      ],
      AppLanguage.korean: <String>[
        'iPod을 찾을 수 없습니다.',
        '케이블 연결과 iPod 잠금 해제를 확인하고 Finder 사이드바의 위치에 표시되는지 확인하세요. Finder 또는 음악 앱이 동기화 중이면 완료 후 다시 시도하세요. /Volumes/IPOD 같은 마운트 지점을 지정할 수도 있습니다.',
        '케이블 연결과 iPod 잠금 해제를 확인하고 파일 탐색기의 내 PC에 표시되는지 확인하세요. iTunes 또는 Apple Devices가 동기화 중이면 완료 후 다시 시도하세요. D:\\ 같은 드라이브를 지정할 수도 있습니다.',
      ],
    };

    for (final entry in expected.entries) {
      final l10n = AppLocalizations(entry.key);
      expect(l10n.deviceNotFoundTitle(), entry.value[0]);
      expect(l10n.deviceNotFoundHint(windows: false), entry.value[1]);
      expect(l10n.deviceNotFoundHint(windows: true), entry.value[2]);
    }
    expect(
      isDeviceNotFoundMessage(
        'No iPod was found. Check the cable.\n请确认数据线连接正常。',
      ),
      isTrue,
    );
  });

  testWidgets('语言设置在大字体窄宽度下不溢出', (tester) async {
    tester.view.physicalSize = const Size(900, 715);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final state = AppState(api: ApiClient(baseUrl: 'http://127.0.0.1:1'));
    final backend = BackendService(port: 1);
    addTearDown(state.dispose);
    addTearDown(backend.dispose);
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider<AppState>.value(value: state),
          ChangeNotifierProvider<BackendService>.value(value: backend),
        ],
        child: MaterialApp(
          theme: buildTheme(),
          locale: const Locale('ko'),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(
              context,
            ).copyWith(textScaler: const TextScaler.linear(1.4)),
            child: child!,
          ),
          home: const Scaffold(body: SettingsPage()),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    expect(tester.takeException(), isNull);
  });
}
