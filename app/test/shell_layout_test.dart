import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:ipod_manager/pages/shell.dart';
import 'package:ipod_manager/theme.dart';
import 'package:ipod_manager/widgets/status_bar.dart';

const _tabs = <({IconData icon, IconData selected, String label})>[
  (icon: Icons.person_outline, selected: Icons.person, label: '账号'),
  (icon: Icons.queue_music_outlined, selected: Icons.queue_music, label: '歌单'),
  (icon: Icons.sync_alt_outlined, selected: Icons.sync_alt, label: '格式转换'),
  (icon: Icons.pending_outlined, selected: Icons.pending, label: '进度'),
  (
    icon: Icons.sd_storage_outlined,
    selected: Icons.sd_storage,
    label: 'iPod 音乐管理',
  ),
  (icon: Icons.photo_outlined, selected: Icons.photo, label: 'iPod 相册'),
  (icon: Icons.tune_outlined, selected: Icons.tune, label: 'iPod 设置'),
  (icon: Icons.settings_outlined, selected: Icons.settings, label: '设置'),
];

void main() {
  testWidgets('最小窗口和大字体下菜单可滚动且弹出按钮保持可见', (tester) async {
    tester.view.physicalSize = const Size(900, 560);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      MaterialApp(
        theme: buildTheme(),
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(
            context,
          ).copyWith(textScaler: const TextScaler.linear(2)),
          child: child!,
        ),
        home: Scaffold(
          body: Row(
            children: <Widget>[
              ShellNavigation(
                tabs: _tabs,
                selectedIndex: 0,
                onDestinationSelected: (_) {},
                ejecting: false,
              ),
              const Expanded(child: ColoredBox(color: Colors.white)),
            ],
          ),
        ),
      ),
    );

    expect(tester.takeException(), isNull);
    expect(
      find.byKey(const ValueKey<String>('shell-navigation-list')),
      findsOneWidget,
    );
    expect(find.byKey(const ValueKey<String>('shell-eject')), findsOneWidget);
    expect(tester.getSize(find.byType(ShellNavigation)).width, 156);
  });

  testWidgets('窄窗口和大字体下顶部状态栏不会横向溢出', (tester) async {
    tester.view.physicalSize = const Size(900, 560);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      MaterialApp(
        theme: buildTheme(),
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(
            context,
          ).copyWith(textScaler: const TextScaler.linear(2)),
          child: child!,
        ),
        home: const Scaffold(
          body: Column(
            children: <Widget>[
              TopStatusBar(status: null, error: '后端响应超时，这是一段用于验证状态栏布局的较长错误信息'),
              Expanded(child: ColoredBox(color: Colors.white)),
            ],
          ),
        ),
      ),
    );

    expect(tester.takeException(), isNull);
    expect(
      find.byKey(const ValueKey<String>('top-status-scroll')),
      findsOneWidget,
    );
  });
}
