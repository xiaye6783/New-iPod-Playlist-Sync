/// 设置页：同步参数、缓存和后端调试。
///
/// 这一页承担了两件容易被忽略但很要紧的事：
///
/// * **设备信息要分清"可改"和"只读"**。设备名存在 iTunesDB 里（能改），
///   序列号和 FireWire GUID 来自 Device/SysInfo（硬件信息，改不了）。
///   不标出来的话用户会以为都能改，然后到处找不到入口。
/// * **后端是自动拉起的子进程，用户看不见它的控制台**。所以这里有完整
///   的调试面板：实时日志、环境信息、环境自检、重启。没有它，出问题只能猜。
library;

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../services/backend.dart';
import '../services/app_data.dart';
import '../state/app_state.dart';
import '../l10n/app_localizations.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/log_view.dart';
import '../services/shell.dart';
import '../widgets/job_schedule.dart';

class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  static const MethodChannel _aboutAudioChannel = MethodChannel(
    'com.ipodplaylistsync/about_audio',
  );

  AppSettings? _settings;
  CacheInfo? _cache;
  CacheInfo? _qqCache;
  EnvInfo? _env;
  String? _error;
  bool _busy = false;
  int _aboutTapCount = 0;
  int _aboutQuarterTurns = 0;
  bool _aboutEasterEggActive = false;
  int _defaultTab = 0;
  AppDataMigrationInfo? _migrationInfo;

  final GlobalKey<LogViewState> _logKey = GlobalKey<LogViewState>();

  ApiClient get _api => context.read<AppState>().api;

  @override
  void dispose() {
    unawaited(_stopAboutAudio());
    super.dispose();
  }

  Future<void> _stopAboutAudio() async {
    try {
      await _aboutAudioChannel.invokeMethod<void>('stop');
    } on PlatformException {
      // 页面销毁时静默收尾，避免退出过程中再显示提示。
    }
  }

  Future<void> _onAboutIconTap() async {
    final nextTapCount = _aboutTapCount + 1;
    setState(() {
      _aboutTapCount = nextTapCount;
      _aboutQuarterTurns += 1;
    });

    if (nextTapCount < 8) return;

    if (_aboutEasterEggActive) {
      await _stopAboutAudio();
      if (!mounted) return;
      setState(() {
        _aboutEasterEggActive = false;
        _aboutTapCount = 0;
        _aboutQuarterTurns = 0;
      });
      return;
    }

    try {
      await _aboutAudioChannel.invokeMethod<void>('play');
      if (!mounted) return;
      setState(() {
        _aboutEasterEggActive = true;
        _aboutTapCount = 0;
      });
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _aboutTapCount = 0;
        _aboutQuarterTurns = 0;
      });
      _toast(e.message ?? '音频播放失败', error: true);
    }
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      unawaited(_loadAll());
    });
  }

  Future<void> _loadAll() async {
    if (!mounted) return;
    setState(() => _busy = true);
    final api = _api;
    final appState = context.read<AppState>();
    final migration = AppDataMigration();
    try {
      final results = await Future.wait(<Future<Object>>[
        api.settings(),
        api.cache(),
        api.cache(platform: MusicPlatform.qqmusic),
        api.env(),
      ]);
      if (!mounted) return;
      setState(() {
        _settings = results[0] as AppSettings;
        _cache = results[1] as CacheInfo;
        _qqCache = results[2] as CacheInfo;
        _env = results[3] as EnvInfo;
        _error = null;
        _defaultTab = appState.defaultTab;
      });
      final migrationInfo = await migration.inspect();
      if (mounted) setState(() => _migrationInfo = migrationInfo);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _toast(String message, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: AppText(message),
        backgroundColor: error ? StatusColors.error : null,
      ),
    );
  }

  Future<void> _run(Future<String> Function() action) async {
    setState(() => _busy = true);
    try {
      final message = await action();
      _toast(message);
      await _loadAll();
      if (mounted) await context.read<AppState>().refreshNow();
    } catch (e) {
      _toast(e.toString(), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _transferData() async {
    final l10n = context.l10n;
    final info = _migrationInfo;
    if (info == null || !info.available) {
      _toast(l10n.text('oldDataSourceMissing'), error: true);
      return;
    }
    setState(() => _busy = true);
    try {
      final result = await AppDataMigration().transfer(info);
      _toast(result.message);
    } catch (error) {
      _toast(l10n.text('dataTransferFailed', {'error': error}), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _deleteOldData() async {
    final l10n = context.l10n;
    final info = _migrationInfo;
    if (info == null || !info.available) {
      _toast(l10n.text('oldDataSourceMissing'), error: true);
      return;
    }
    final confirmed = await _confirm(
      title: l10n.text('deleteOldDataTitle'),
      body: l10n.text('deleteOldDataBody', {'paths': info.sourcePaths}),
      confirmText: l10n.text('deleteOldDataConfirm'),
    );
    if (!confirmed || !mounted) return;
    setState(() => _busy = true);
    try {
      await AppDataMigration().deleteOldData(info);
      _toast(l10n.text('oldDataDeleted'));
      await _loadAll();
    } catch (error) {
      _toast(l10n.text('deleteOldDataFailed', {'error': error}), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: <Widget>[
        ListView(
          padding: const EdgeInsets.all(18),
          children: <Widget>[
            if (_error != null) ...<Widget>[
              Notice(
                icon: Icons.error_outline,
                title: '有些设置没读出来',
                text: _error!,
                color: StatusColors.error,
                action: TextButton(
                  onPressed: _loadAll,
                  child: const AppText('重试'),
                ),
              ),
              const SizedBox(height: 18),
            ],
            const SectionTitle(
              title: '多平台同步设置',
              subtitle: '网易云音乐、QQ 音乐等平台共用这些同步参数',
            ),
            const SizedBox(height: 4),
            _SyncSection(
              settings: _settings,
              busy: _busy,
              onQuality: (value) =>
                  _run(() => _api.updateSettings(quality: value)),
              onInterval: (value) =>
                  _run(() => _api.updateSettings(minInterval: value)),
            ),
            const SizedBox(height: 26),
            SectionTitle(
              title: context.tr('appearance'),
              subtitle: context.tr('appearanceSubtitle'),
            ),
            const SizedBox(height: 4),
            _LanguageSection(
              value: context.watch<AppState>().language,
              busy: _busy,
              onChanged: (value) async {
                final state = context.read<AppState>();
                await state.setLanguage(value);
                if (mounted) {
                  _toast(AppLocalizations(state.language).text('saved'));
                }
              },
            ),
            const SizedBox(height: 4),
            _HomePageSection(
              value: _defaultTab,
              busy: _busy,
              onChanged: (value) async {
                setState(() => _defaultTab = value);
                await context.read<AppState>().setDefaultTab(value);
                _toast('已保存默认主界面');
              },
            ),
            const SizedBox(height: 26),
            _MigrationSection(
              info: _migrationInfo,
              busy: _busy,
              onTransfer: _transferData,
              onDelete: _deleteOldData,
            ),
            const SizedBox(height: 26),
            const SectionTitle(
              title: '网易云音乐本地缓存',
              subtitle: '下载到本地的文件；清掉不会影响 iPod 上已有的歌',
            ),
            const SizedBox(height: 4),
            _CacheSection(
              cache: _cache,
              busy: _busy,
              onClear: () async {
                final confirmed = await _confirm(
                  title: '清空网易云音乐缓存',
                  body:
                      '会删掉本地下好的文件（${_cache?.sizeText ?? ''}）'
                      '和对应的下载记录。\n'
                      'iPod 上已有的歌不受影响，但下次同步要重新下载。',
                  confirmText: '清空',
                );
                if (confirmed) await _run(() => _api.clearCache());
              },
            ),
            const SizedBox(height: 26),
            const SectionTitle(
              title: 'QQ 音乐本地缓存',
              subtitle: '与网易云缓存分开保存；清掉不会影响 iPod 上已有的歌',
            ),
            const SizedBox(height: 4),
            _CacheSection(
              cache: _qqCache,
              busy: _busy,
              onClear: () async {
                final confirmed = await _confirm(
                  title: '清空 QQ 音乐缓存',
                  body:
                      '会删掉 QQ 音乐本地下好的文件（${_qqCache?.sizeText ?? ''}）'
                      '和对应的下载记录。\n'
                      '网易云缓存和 iPod 上已有的歌不受影响。',
                  confirmText: '清空',
                );
                if (confirmed) {
                  await _run(
                    () => _api.clearCache(platform: MusicPlatform.qqmusic),
                  );
                }
              },
            ),
            const SizedBox(height: 26),
            _BackendSection(
              env: _env,
              logKey: _logKey,
              api: _api,
              jobs: context.watch<AppState>().jobs,
              onExport: _export,
              onDoctor: () async {
                // 先把 AppState 取出来：await 之后再碰 context 会踩
                // "BuildContext across async gaps"，而且这时候页面可能已经不在树上了
                final appState = context.read<AppState>();
                try {
                  await _api.runDoctor();
                  _toast('已开始环境自检，看下面的日志');
                  _logKey.currentState?.refreshNow();
                  await appState.refreshNow();
                } catch (e) {
                  _toast(e.toString(), error: true);
                }
              },
            ),
            const SizedBox(height: 26),
            const SectionTitle(title: '关于应用'),
            const SizedBox(height: 4),
            _AboutAppSection(
              quarterTurns: _aboutQuarterTurns,
              active: _aboutEasterEggActive,
              onIconTap: _onAboutIconTap,
            ),
            const SizedBox(height: 30),
          ],
        ),
        if (_busy)
          const Positioned(
            top: 0,
            left: 0,
            right: 0,
            child: LinearProgressIndicator(minHeight: 2),
          ),
      ],
    );
  }

  /// 导出诊断记录。跟下载页那个是同一个接口——出问题时手边哪个页面
  /// 方便就从哪个导。
  Future<void> _export() async {
    setState(() => _busy = true);
    try {
      final result = await _api.exportDiagnostics();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const AppText('已导出诊断记录'),
          content: SizedBox(
            width: 520,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                const AppText(
                  '把这个文件发出来就能定位问题——里面有环境、设备、设置、'
                  '每个作业干了什么、逐首歌的结果，还有完整日志。',
                  style: TextStyle(fontSize: 12.5, height: 1.6),
                ),
                const SizedBox(height: 14),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Theme.of(ctx).colorScheme.surfaceContainerHighest,
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: SelectableText(
                    result.path,
                    style: const TextStyle(
                      fontSize: 12,
                      fontFamily: 'Consolas',
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  context.tr('diagnosticsSummary', {
                    'size': result.sizeText,
                    'lines': result.lines,
                    'jobs': result.jobs,
                  }),
                  style: TextStyle(
                    fontSize: 12,
                    color: Theme.of(ctx).colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          actions: <Widget>[
            TextButton.icon(
              icon: const Icon(Icons.copy, size: 16),
              label: const AppText('复制路径'),
              onPressed: () async {
                await Clipboard.setData(ClipboardData(text: result.path));
                if (ctx.mounted) Navigator.of(ctx).pop();
                _toast('路径已复制到剪贴板');
              },
            ),
            TextButton.icon(
              icon: const Icon(Icons.folder_open, size: 16),
              label: const AppText('打开所在文件夹'),
              onPressed: () async {
                final ok = await revealInExplorer(result.path);
                if (!ctx.mounted) return;
                Navigator.of(ctx).pop();
                if (!ok) _toast('打不开文件夹', error: true);
              },
            ),
            FilledButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const AppText('知道了'),
            ),
          ],
        ),
      );
    } catch (e) {
      _toast(e.toString(), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<bool> _confirm({
    required String title,
    required String body,
    required String confirmText,
  }) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: AppText(title),
        content: AppText(body, style: const TextStyle(height: 1.6)),
        actions: <Widget>[
          // 取消放在前面、默认不聚焦：手滑按回车不该执行危险操作
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const AppText('取消'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(ctx).colorScheme.error,
            ),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: AppText(confirmText),
          ),
        ],
      ),
    );
    return result ?? false;
  }
}

// ──────────────────────────────────────────────────────────────────────
// 关于应用
// ──────────────────────────────────────────────────────────────────────

class _AboutAppSection extends StatelessWidget {
  const _AboutAppSection({
    required this.quarterTurns,
    required this.active,
    required this.onIconTap,
  });

  final int quarterTurns;
  final bool active;
  final VoidCallback onIconTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final iconImage = Image.asset(
      'assets/images/app_icon.png',
      width: 112,
      height: 112,
      fit: BoxFit.contain,
      filterQuality: FilterQuality.high,
    );
    final icon = Semantics(
      button: true,
      label: context.tr('aboutIconSemantics'),
      child: InkWell(
        key: const ValueKey<String>('about-app-icon'),
        onTap: onIconTap,
        borderRadius: BorderRadius.circular(8),
        child: Padding(
          padding: const EdgeInsets.all(4),
          child: AnimatedRotation(
            turns: -quarterTurns / 4,
            duration: const Duration(milliseconds: 240),
            curve: Curves.easeOutCubic,
            child: active
                ? ColorFiltered(
                    colorFilter: const ColorFilter.mode(
                      Color(0xFFFF3030),
                      BlendMode.modulate,
                    ),
                    child: iconImage,
                  )
                : iconImage,
          ),
        ),
      ),
    );
    final iconWithVersion = Column(
      mainAxisSize: MainAxisSize.min,
      children: <Widget>[
        icon,
        const SizedBox(height: 4),
        AppText(
          '0.4.1',
          style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
        ),
      ],
    );

    final details = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        const AppText(
          'iPod Playlist Sync',
          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 6),
        Text(
          context.tr('aboutDescription'),
          style: TextStyle(
            fontSize: 12.5,
            height: 1.55,
            color: scheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 16),
        Text(
          context.tr('aboutDisclaimerTitle'),
          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 7),
        Text(
          context.tr('aboutDisclaimerBody'),
          style: TextStyle(fontSize: 12, height: 1.65),
        ),
      ],
    );

    return InfoCard(
      child: LayoutBuilder(
        builder: (context, constraints) {
          if (constraints.maxWidth < 620) {
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Center(child: iconWithVersion),
                const SizedBox(height: 16),
                details,
              ],
            );
          }
          return Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              SizedBox(width: 144, child: Center(child: iconWithVersion)),
              const SizedBox(width: 18),
              Expanded(child: details),
            ],
          );
        },
      ),
    );
  }
}

// ──────────────────────────────────────────────────────────────────────
// 同步设置
// ──────────────────────────────────────────────────────────────────────

class _SyncSection extends StatelessWidget {
  const _SyncSection({
    required this.settings,
    required this.busy,
    required this.onQuality,
    required this.onInterval,
  });

  final AppSettings? settings;
  final bool busy;
  final ValueChanged<String> onQuality;
  final ValueChanged<double> onInterval;

  @override
  Widget build(BuildContext context) {
    final data = settings;
    if (data == null) return const LoadingLine(text: '正在读取设置…');

    final scheme = Theme.of(context).colorScheme;

    return InfoCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          const AppText(
            '音质档位',
            style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 4),
          AppText(
            context.tr('qualityHint'),
            style: TextStyle(
              fontSize: 11.5,
              color: scheme.onSurfaceVariant,
              height: 1.5,
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 10,
            children: <Widget>[
              for (final option in data.qualityOptions)
                ChoiceChip(
                  label: AppText(
                    context.tr(switch (option.value) {
                      'standard' => 'qualityStandard',
                      'exhigh' => 'qualityVeryHigh',
                      'lossless' => 'qualityLossless',
                      _ => option.label,
                    }),
                  ),
                  selected: option.value == data.quality,
                  onSelected: busy ? null : (_) => onQuality(option.value),
                ),
            ],
          ),
          const Divider(height: 30),
          Row(
            children: <Widget>[
              const AppText(
                '请求间隔',
                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
              ),
              const SizedBox(width: 10),
              AppText(
                context.tr('secondsValue', {
                  'value': data.minInterval.toStringAsFixed(2),
                }),
                style: TextStyle(
                  fontSize: 13,
                  color: scheme.primary,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          AppText(
            context.tr('requestIntervalHint', {
              'value': data.minIntervalFloor.toStringAsFixed(2),
            }),
            style: TextStyle(
              fontSize: 11.5,
              color: scheme.onSurfaceVariant,
              height: 1.5,
            ),
          ),
          const SizedBox(height: 6),
          Slider(
            value: data.minInterval.clamp(data.minIntervalFloor, 1.5),
            min: data.minIntervalFloor,
            max: 1.5,
            divisions: ((1.5 - data.minIntervalFloor) / 0.05).floor(),
            label: context.tr('secondsValue', {
              'value': data.minInterval.toStringAsFixed(2),
            }),
            onChanged: busy ? null : onInterval,
          ),
        ],
      ),
    );
  }
}

class _HomePageSection extends StatelessWidget {
  const _HomePageSection({
    required this.value,
    required this.busy,
    required this.onChanged,
  });

  final int value;
  final bool busy;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) {
    final pages = <String>[
      context.tr('account'),
      context.tr('playlists'),
      context.tr('conversion'),
      context.tr('progress'),
      context.tr('musicManagement'),
      context.tr('photos'),
      context.tr('ipodSettings'),
      context.tr('settings'),
    ];
    return InfoCard(
      child: Row(
        children: <Widget>[
          const Icon(Icons.home_outlined, size: 20),
          const SizedBox(width: 10),
          AppText(context.tr('defaultPage')),
          const SizedBox(width: 16),
          Expanded(
            child: DropdownButton<int>(
              isExpanded: true,
              value: value,
              onChanged: busy
                  ? null
                  : (next) => next == null ? null : onChanged(next),
              items: [
                for (var i = 0; i < pages.length; i++)
                  DropdownMenuItem(value: i, child: AppText(pages[i])),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _LanguageSection extends StatelessWidget {
  const _LanguageSection({
    required this.value,
    required this.busy,
    required this.onChanged,
  });

  final AppLanguage value;
  final bool busy;
  final ValueChanged<AppLanguage> onChanged;

  @override
  Widget build(BuildContext context) {
    return InfoCard(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final selector = SizedBox(
            width: constraints.maxWidth < 520 ? double.infinity : 150,
            child: DropdownButton<AppLanguage>(
              value: value,
              isExpanded: true,
              onChanged: busy
                  ? null
                  : (next) => next == null ? null : onChanged(next),
              items: <DropdownMenuItem<AppLanguage>>[
                for (final language in AppLanguage.values)
                  DropdownMenuItem<AppLanguage>(
                    value: language,
                    child: AppText(
                      language.nativeName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
            ),
          );
          final description = Row(
            children: <Widget>[
              const Icon(Icons.language_outlined, size: 20),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    AppText(
                      context.tr('language'),
                      style: const TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 2),
                    AppText(
                      context.tr('languageSubtitle'),
                      style: TextStyle(
                        fontSize: 11.5,
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          );
          if (constraints.maxWidth < 520) {
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: <Widget>[
                description,
                const SizedBox(height: 10),
                selector,
              ],
            );
          }
          return Row(
            children: <Widget>[
              Expanded(child: description),
              const SizedBox(width: 18),
              selector,
            ],
          );
        },
      ),
    );
  }
}

class _MigrationSection extends StatelessWidget {
  const _MigrationSection({
    required this.info,
    required this.busy,
    required this.onTransfer,
    required this.onDelete,
  });

  final AppDataMigrationInfo? info;
  final bool busy;
  final VoidCallback onTransfer;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final available = info?.available == true;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        SectionTitle(
          title: context.tr('dataMigration'),
          subtitle: context.tr('dataMigrationSubtitle'),
        ),
        const SizedBox(height: 4),
        InfoCard(
          title: context.tr(
            available ? 'oldDataDetected' : 'oldDataNotDetected',
          ),
          subtitle: available
              ? context.tr('oldDataDetectedHint')
              : context.tr('oldDataNotDetectedHint'),
          child: Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: <Widget>[
              SizedBox(
                width: 430,
                child: AppText(
                  info?.sourcePaths.isNotEmpty == true
                      ? info!.sourcePaths
                      : context.tr('oldDataFolderMissing'),
                  style: const TextStyle(
                    fontSize: 11.5,
                    fontFamily: 'Consolas',
                  ),
                ),
              ),
              OutlinedButton.icon(
                onPressed: busy || !available ? null : onTransfer,
                icon: const Icon(Icons.drive_file_move_outlined, size: 17),
                label: const AppText('立即转移'),
              ),
              OutlinedButton.icon(
                onPressed: busy || !available ? null : onDelete,
                icon: const Icon(Icons.delete_outline, size: 17),
                label: const AppText('删除旧数据'),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

// ──────────────────────────────────────────────────────────────────────
// 缓存
// ──────────────────────────────────────────────────────────────────────

class _CacheSection extends StatelessWidget {
  const _CacheSection({
    required this.cache,
    required this.busy,
    required this.onClear,
  });

  final CacheInfo? cache;
  final bool busy;
  final VoidCallback onClear;

  @override
  Widget build(BuildContext context) {
    final data = cache;
    if (data == null) return const LoadingLine(text: '正在统计缓存…');

    final scheme = Theme.of(context).colorScheme;

    return InfoCard(
      trailing: OutlinedButton.icon(
        icon: const Icon(Icons.delete_sweep_outlined, size: 17),
        label: const AppText('清空缓存'),
        onPressed: busy || data.files == 0 ? null : onClear,
      ),
      title: context.tr('cacheFileSummary', {
        'files': data.files,
        'size': data.sizeText,
      }),
      subtitle: data.dir,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          if (!data.consistent) ...<Widget>[
            const SizedBox(height: 4),
            Notice(
              icon: Icons.warning_amber_outlined,
              title: '缓存和记录对不上',
              text: context.tr('cacheMismatchBody', {
                'files': data.files,
                'records': data.records,
              }),
              color: StatusColors.warn,
            ),
          ] else ...<Widget>[
            const SizedBox(height: 4),
            Text(
              context.tr('cacheConsistent', {'records': data.records}),
              style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
            ),
          ],
        ],
      ),
    );
  }
}

// ──────────────────────────────────────────────────────────────────────
// 后端 / 调试
// ──────────────────────────────────────────────────────────────────────

class _BackendSection extends StatelessWidget {
  const _BackendSection({
    required this.env,
    required this.logKey,
    required this.api,
    required this.jobs,
    required this.onDoctor,
    required this.onExport,
  });

  final EnvInfo? env;
  final GlobalKey<LogViewState> logKey;
  final ApiClient api;
  final JobsSnapshot? jobs;
  final VoidCallback onDoctor;
  final VoidCallback onExport;

  @override
  Widget build(BuildContext context) {
    final backend = context.watch<BackendService>();

    final (String phaseText, Color phaseColor) = switch (backend.phase) {
      BackendPhase.idle => ('未启动', StatusColors.idle),
      BackendPhase.starting => ('启动中', StatusColors.warn),
      BackendPhase.ready => ('就绪', StatusColors.ok),
      BackendPhase.failed => ('启动失败', StatusColors.error),
      BackendPhase.stopped => ('已停止', StatusColors.idle),
    };

    final info = env;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        const SectionTitle(title: '后端', subtitle: '由本程序自动拉起；这里的日志就是它的原始输出'),
        const SizedBox(height: 4),
        InfoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Wrap(
                spacing: 26,
                runSpacing: 12,
                children: <Widget>[
                  Stat('状态', phaseText, color: phaseColor),
                  Stat('端口', '${backend.port}'),
                  Stat('PID', backend.pid?.toString() ?? '—'),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: <Widget>[
                  Dot(phaseColor),
                  const SizedBox(width: 8),
                  Expanded(
                    child: AppText(
                      backend.message,
                      style: const TextStyle(fontSize: 12.5),
                    ),
                  ),
                ],
              ),
              if (backend.reused) ...<Widget>[
                const SizedBox(height: 10),
                const Notice(
                  icon: Icons.link,
                  text:
                      '这个后端是之前就在跑的（上一次没退干净、或者你手动起的），'
                      '本程序直接复用了它，没有另起一个。',
                ),
              ],
              const Divider(height: 28),
              Row(
                children: <Widget>[
                  OutlinedButton.icon(
                    icon: const Icon(Icons.restart_alt, size: 17),
                    label: const AppText('重启后端'),
                    onPressed: backend.phase == BackendPhase.starting
                        ? null
                        : () => backend.restart(),
                  ),
                  const SizedBox(width: 10),
                  OutlinedButton.icon(
                    icon: const Icon(Icons.monitor_heart_outlined, size: 17),
                    label: const AppText('环境自检'),
                    onPressed: onDoctor,
                  ),
                  const SizedBox(width: 10),
                  OutlinedButton.icon(
                    icon: const Icon(Icons.ios_share, size: 17),
                    label: const AppText('导出诊断记录'),
                    onPressed: onExport,
                  ),
                ],
              ),
            ],
          ),
        ),
        if (info != null) ...<Widget>[
          const SizedBox(height: 14),
          InfoCard(
            title: '环境',
            rows: <InfoRow>[
              InfoRow('Python', info.python),
              InfoRow('ipod-cli', info.ipodCli),
              InfoRow(
                'ffmpeg',
                info.ffmpegOk ? info.ffmpeg : '✗ 未找到（无法转码 FLAC 等格式）',
                mono: info.ffmpegOk,
              ),
              InfoRow('网易云服务', info.baseUrl, mono: true),
              InfoRow('状态库', info.dbPath, mono: true),
              InfoRow('缓存目录', info.cacheDir, mono: true),
            ],
          ),
        ],
        const SizedBox(height: 14),
        InfoCard(
          title: '作业日程',
          subtitle: context.tr('jobHistoryHint'),
          child: JobSchedule(api: api, snapshot: jobs),
        ),
        const SizedBox(height: 14),
        InfoCard(
          title: '后端日志',
          subtitle: '日志用 seq 游标增量拉取，不会越用越卡',
          child: LogView(
            key: logKey,
            fetcher: ({int since = 0}) => api.debugLog(since: since),
            onClear: api.clearDebugLog,
            height: 300,
          ),
        ),
      ],
    );
  }
}
