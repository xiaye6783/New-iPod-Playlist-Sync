/// 主界面骨架：左侧导航 + 顶部状态条 + 内容区。
library;

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import '../l10n/app_localizations.dart';
import '../widgets/common.dart';
import '../widgets/status_bar.dart';
import 'account_page.dart';
import 'download_page.dart';
import 'format_conversion_page.dart';
import 'library_page.dart';
import 'ipod_settings_page.dart';
import 'ipod_photos_page.dart';
import 'playlist_page.dart';
import 'settings_page.dart';

class Shell extends StatefulWidget {
  const Shell({super.key});

  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> {
  int _index = 0;
  bool _ejecting = false;

  @override
  void initState() {
    super.initState();
    final state = context.read<AppState>();
    // 偏好文件可能来自旧版本；主导航现在固定为 8 个入口，越界时回到
    // 第一个页面，避免内容区出现空白或落入错误分支。
    _index = state.defaultTab.clamp(0, 7);
    // 偏好已在启动闸门中读取，这里只负责响应后续设置变更。
  }

  static const _tabIcons = <({IconData icon, IconData selected})>[
    (icon: Icons.account_circle_outlined, selected: Icons.account_circle),
    (icon: Icons.queue_music_outlined, selected: Icons.queue_music),
    (icon: Icons.sync_alt_outlined, selected: Icons.sync_alt),
    // 「下载」改成「进度」：这页现在同时显示下载和同步的进度，
    // 而且同步才是最长的那一段（转码 + 写入 iPod）。叫"下载"会让人
    // 在同步卡住时根本想不到来这儿看。
    (icon: Icons.hourglass_bottom_outlined, selected: Icons.hourglass_bottom),
    (icon: Icons.sd_storage_outlined, selected: Icons.sd_storage),
    (icon: Icons.photo_library_outlined, selected: Icons.photo_library),
    (icon: Icons.tune_outlined, selected: Icons.tune),
    (icon: Icons.settings_outlined, selected: Icons.settings),
  ];

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final connected = state.status?.ipod.connected == true;
    final hasWork = state.jobs?.hasWork == true;
    final labels = <String>[
      context.tr('account'),
      context.tr('playlists'),
      context.tr('conversion'),
      context.tr('progress'),
      context.tr('musicManagement'),
      context.tr('photos'),
      context.tr('ipodSettings'),
      context.tr('settings'),
    ];
    final tabs = <({IconData icon, IconData selected, String label})>[
      for (var i = 0; i < _tabIcons.length; i++)
        (
          icon: _tabIcons[i].icon,
          selected: _tabIcons[i].selected,
          label: labels[i],
        ),
    ];

    return Scaffold(
      body: Column(
        children: <Widget>[
          TopStatusBar(
            status: state.status,
            platformStatus: state.platformStatus,
            jobs: state.jobs,
            error: state.error,
            onJobsTap: () => setState(() => _index = 3),
            onRefresh: state.refreshStatus,
          ),
          Expanded(
            child: Row(
              children: <Widget>[
                ShellNavigation(
                  tabs: tabs,
                  selectedIndex: _index,
                  onDestinationSelected: (i) => setState(() => _index = i),
                  ejecting: _ejecting,
                  onEject: connected && !hasWork && !_ejecting
                      ? () => _ejectIpod(state)
                      : null,
                ),
                const VerticalDivider(width: 1),
                Expanded(child: _body()),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _ejectIpod(AppState state) async {
    final guidance = context.tr(
      Platform.isWindows ? 'windowsEjectHint' : 'macEjectHint',
    );
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: AppText(context.tr('ejectTitle')),
        content: AppText(guidance),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: AppText(context.tr('cancel')),
          ),
          FilledButton.icon(
            onPressed: () => Navigator.pop(dialogContext, true),
            icon: const Icon(Icons.eject_outlined),
            label: AppText(context.tr('safeEject')),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _ejecting = true);
    try {
      final message = await state.api.ejectDevice();
      if (!mounted) return;
      state.markIpodEjected();
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: AppText(message)));
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: AppText(error.toString())));
    } finally {
      if (mounted) setState(() => _ejecting = false);
    }
  }

  Widget _body() {
    return switch (_index) {
      0 => const AccountPage(),
      1 => const PlaylistPage(),
      2 => const FormatConversionPage(),
      3 => const DownloadPage(),
      4 => const LibraryPage(),
      5 => const IpodPhotosPage(),
      6 => const IpodSettingsPage(),
      _ => const SettingsPage(),
    };
  }
}

/// 高度不足时只滚动菜单项，弹出按钮始终固定在底部。
///
/// `NavigationRail` 会一次性布置所有 destination 和 trailing；在最小窗口、
/// 大字体或较长的翻译下，它可能发生纵向溢出并连带影响右侧内容区绘制。
class ShellNavigation extends StatelessWidget {
  const ShellNavigation({
    super.key,
    required this.tabs,
    required this.selectedIndex,
    required this.onDestinationSelected,
    required this.ejecting,
    this.onEject,
  });

  final List<({IconData icon, IconData selected, String label})> tabs;
  final int selectedIndex;
  final ValueChanged<int> onDestinationSelected;
  final bool ejecting;
  final VoidCallback? onEject;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final railTheme = theme.navigationRailTheme;

    return ColoredBox(
      color: railTheme.backgroundColor ?? theme.colorScheme.surface,
      child: SizedBox(
        width: 156,
        child: Column(
          children: <Widget>[
            Expanded(
              child: ListView.builder(
                key: const ValueKey<String>('shell-navigation-list'),
                padding: const EdgeInsets.symmetric(vertical: 8),
                itemCount: tabs.length,
                itemBuilder: (context, index) {
                  final tab = tabs[index];
                  final selected = index == selectedIndex;
                  return Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 2,
                    ),
                    child: Material(
                      color: selected
                          ? railTheme.indicatorColor ??
                                theme.colorScheme.secondaryContainer
                          : Colors.transparent,
                      borderRadius: BorderRadius.circular(6),
                      child: InkWell(
                        key: ValueKey<String>('shell-navigation-$index'),
                        borderRadius: BorderRadius.circular(6),
                        onTap: () => onDestinationSelected(index),
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(minHeight: 48),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 8,
                              vertical: 7,
                            ),
                            child: Row(
                              children: <Widget>[
                                Icon(
                                  selected ? tab.selected : tab.icon,
                                  size: 21,
                                  color: selected
                                      ? railTheme.selectedIconTheme?.color
                                      : railTheme.unselectedIconTheme?.color,
                                ),
                                const SizedBox(width: 9),
                                Expanded(
                                  child: AppText(
                                    tab.label,
                                    maxLines: 2,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontSize: 12.5,
                                      fontWeight: selected
                                          ? FontWeight.w600
                                          : FontWeight.normal,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
            const Divider(),
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 6, 8, 10),
              child: SizedBox(
                width: double.infinity,
                child: TextButton.icon(
                  key: const ValueKey<String>('shell-eject'),
                  onPressed: onEject,
                  icon: Icon(
                    ejecting ? Icons.hourglass_top : Icons.eject_outlined,
                    size: 20,
                  ),
                  label: AppText(
                    ejecting ? context.tr('ejecting') : context.tr('eject'),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
