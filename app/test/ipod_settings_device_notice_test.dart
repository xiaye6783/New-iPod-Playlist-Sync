import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:ipod_manager/api/models.dart';
import 'package:ipod_manager/l10n/app_localizations.dart';
import 'package:ipod_manager/pages/ipod_settings_page.dart';
import 'package:ipod_manager/widgets/common.dart';

DeviceInfo _device({
  required bool connected,
  String error = '',
  String hint = '',
}) => DeviceInfo(connected: connected, error: error, hint: hint);

void main() {
  const english = AppLocalizations(AppLanguage.english);
  const macHint =
      'Check the cable, unlock the iPod, and make sure it appears under Locations in the Finder sidebar. If Finder or Music is syncing, wait for it to finish and try again. You can also specify a mount point such as /Volumes/IPOD.';

  test('connected=false maps the backend error to separate title and text', () {
    final notice = deviceNotFoundNotice(
      _device(connected: false, error: '未检测到 iPod'),
      english,
      windows: false,
    );

    expect(notice?.title, 'iPod Not Found.');
    expect(notice?.text, macHint);
  });

  test('a complete English guidance string is never used as the title', () {
    final notice = deviceNotFoundNotice(
      _device(connected: true, error: macHint),
      english,
      windows: false,
    );

    expect(notice?.title, 'iPod Not Found.');
    expect(notice?.title, isNot(macHint));
    expect(notice?.text, macHint);
  });

  test('not-found error and hint collapse to one localized body', () {
    final notice = deviceNotFoundNotice(
      _device(
        connected: true,
        error: 'DeviceNotFoundError: No iPod was found.',
        hint: macHint,
      ),
      english,
      windows: false,
    );

    expect(notice, (title: 'iPod Not Found.', text: macHint));
  });

  test('an initialized-device warning remains a normal device error', () {
    final notice = deviceNotFoundNotice(
      _device(
        connected: true,
        error: '已识别 iPod，但尚未初始化音乐数据库',
        hint: '请先用 Finder 或 iTunes 初始化。',
      ),
      english,
      windows: false,
    );

    expect(notice, isNull);
  });

  test('a database read failure remains a normal device error', () {
    final notice = deviceNotFoundNotice(
      _device(
        connected: true,
        error: '设备在，但数据库读不出来：invalid database',
        hint: '可以用 `ipod verify` 看详细诊断，或者从备份还原。',
      ),
      english,
      windows: false,
    );

    expect(notice, isNull);
  });

  test('all languages keep separate titles and platform-specific hints', () {
    for (final language in AppLanguage.values) {
      final l10n = AppLocalizations(language);
      final mac = deviceNotFoundNotice(
        _device(connected: false),
        l10n,
        windows: false,
      );
      final windows = deviceNotFoundNotice(
        _device(connected: false),
        l10n,
        windows: true,
      );

      expect(mac?.title, l10n.deviceNotFoundTitle());
      expect(mac?.text, l10n.deviceNotFoundHint(windows: false));
      expect(windows?.title, l10n.deviceNotFoundTitle());
      expect(windows?.text, l10n.deviceNotFoundHint(windows: true));
      expect(mac?.text, isNot(mac?.title));
      expect(windows?.text, isNot(windows?.title));
    }
  });

  test('English Windows and macOS guidance use their own mount wording', () {
    final mac = deviceNotFoundNotice(
      _device(connected: false),
      english,
      windows: false,
    );
    final windows = deviceNotFoundNotice(
      _device(connected: false),
      english,
      windows: true,
    );

    expect(mac?.text, contains('Finder sidebar'));
    expect(mac?.text, contains('/Volumes/IPOD'));
    expect(windows?.text, contains('File Explorer'));
    expect(windows?.text, contains(r'D:\'));
  });

  testWidgets('Notice does not retranslate already-localized content', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('en'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
          AppLocalizations.delegate,
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: const Scaffold(
          body: Notice(
            icon: Icons.usb_off,
            title: 'iPod Not Found.',
            text: macHint,
            alreadyLocalized: true,
          ),
        ),
      ),
    );

    expect(find.text('iPod Not Found.'), findsOneWidget);
    expect(find.text(macHint), findsOneWidget);
  });
}
