/// iPod 音乐管理器 —— 桌面端入口。
///
/// 启动流程：
///   拉起后端 → 等就绪（期间显示实时日志）→ 进主界面
///
/// 退出流程：
///   **杀掉后端进程树**。不杀的话下次启动会撞端口，
///   而且报错信息看起来跟"后端坏了"一模一样，很难查。
library;

import 'dart:async';
// AppExitResponse 定义在 dart:ui（不是 material/services）。
// 用 show 窄导入，免得 dart:ui 的其他符号跟 material 撞名。
import 'dart:ui' show AppExitResponse;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'api/client.dart';
import 'pages/shell.dart';
import 'services/backend.dart';
import 'services/app_data.dart';
import 'services/media_playback.dart';
import 'services/window_title.dart';
import 'state/app_state.dart';
import 'theme.dart';
import 'l10n/app_localizations.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const IpodManagerApp());
}

class IpodManagerApp extends StatefulWidget {
  const IpodManagerApp({super.key});

  @override
  State<IpodManagerApp> createState() => _IpodManagerAppState();
}

class _IpodManagerAppState extends State<IpodManagerApp> {
  late final BackendService _backend;
  late final AppState _appState;
  late final MediaPlaybackController _mediaPlayback;
  AppLifecycleListener? _lifecycle;

  @override
  void initState() {
    super.initState();
    _backend = BackendService(port: kDefaultBackendPort);
    _appState = AppState(api: ApiClient());
    _mediaPlayback = MediaPlaybackController();

    // 关窗口时先把后端收干净。用 AppLifecycleListener 而不是
    // State.dispose —— dispose 在桌面端不一定来得及跑完异步操作。
    _lifecycle = AppLifecycleListener(
      onExitRequested: () async {
        await _backend.stop();
        return AppExitResponse.exit;
      },
    );
  }

  @override
  void dispose() {
    _lifecycle?.dispose();
    _appState.dispose();
    _mediaPlayback.dispose();
    _backend.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        ChangeNotifierProvider<BackendService>.value(value: _backend),
        ChangeNotifierProvider<AppState>.value(value: _appState),
        ChangeNotifierProvider<MediaPlaybackController>.value(
          value: _mediaPlayback,
        ),
      ],
      child: Consumer<AppState>(
        builder: (context, state, _) {
          final title = AppLocalizations(state.language).text('appTitle');
          unawaited(WindowTitleService.setTitle(title));
          return MaterialApp(
            title: title,
            debugShowCheckedModeBanner: false,
            theme: buildTheme(),
            locale: state.language.locale,
            supportedLocales: AppLocalizations.supportedLocales,
            localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
              AppLocalizations.delegate,
              GlobalMaterialLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
              GlobalCupertinoLocalizations.delegate,
            ],
            home: _StartupGate(onReady: () => _appState.startPolling()),
          );
        },
      ),
    );
  }
}

/// 启动闸门：后端没就绪就先给一个能看日志的启动页。
class _StartupGate extends StatefulWidget {
  const _StartupGate({required this.onReady});

  final VoidCallback onReady;

  @override
  State<_StartupGate> createState() => _StartupGateState();
}

class _StartupGateState extends State<_StartupGate> {
  bool _started = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _boot());
  }

  Future<void> _boot() async {
    if (_started) return;
    _started = true;
    final backend = context.read<BackendService>();
    await context.read<AppState>().loadPreferences();
    if (!mounted) return;
    await _offerDataMigration();
    if (!mounted) return;
    final ok = await backend.start();
    if (!mounted) return;
    if (ok) {
      widget.onReady();
      setState(() {});
    }
  }

  Future<void> _offerDataMigration() async {
    final migration = AppDataMigration();
    final info = await migration.inspect();
    if (!info.available || await migration.shouldSuppressPrompt(info.target)) {
      return;
    }
    if (!mounted) return;
    var suppress = false;
    final transfer = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text(context.tr('legacyDataFound')),
          content: SizedBox(
            width: 520,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(context.tr('legacyDataBody')),
                const SizedBox(height: 8),
                Text(
                  context.tr('sourceFolders', {'paths': info.sourcePaths}),
                  style: const TextStyle(fontSize: 11.5),
                ),
                const SizedBox(height: 12),
                Text(
                  context.tr('targetDataFolder', {'path': info.target.path}),
                  style: const TextStyle(fontSize: 11.5),
                ),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: suppress,
                  title: Text(context.tr('doNotAskAgain')),
                  onChanged: (value) =>
                      setDialogState(() => suppress = value ?? false),
                ),
              ],
            ),
          ),
          actions: <Widget>[
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: Text(context.tr('notNow')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: Text(context.tr('transferData')),
            ),
          ],
        ),
      ),
    );
    if (suppress) await migration.setSuppressPrompt(info.target, true);
    if (transfer == true) {
      final result = await migration.transfer(info);
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(context.ui(result.message))));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final backend = context.watch<BackendService>();

    switch (backend.phase) {
      case BackendPhase.ready:
        return const Shell();
      case BackendPhase.idle:
      case BackendPhase.starting:
        return _StartupScreen(backend: backend, failed: false);
      case BackendPhase.failed:
      case BackendPhase.stopped:
        return _StartupScreen(backend: backend, failed: true);
    }
  }
}

class _StartupScreen extends StatelessWidget {
  const _StartupScreen({required this.backend, required this.failed});

  final BackendService backend;
  final bool failed;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;

    return Scaffold(
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  children: <Widget>[
                    if (!failed)
                      const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2.4),
                      )
                    else
                      const Icon(
                        Icons.error_outline,
                        color: StatusColors.error,
                        size: 22,
                      ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        failed
                            ? context.tr('backendStartFailed')
                            : context.tr('backendStarting'),
                        style: const TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  context.ui(backend.message),
                  style: TextStyle(
                    fontSize: 12.5,
                    color: scheme.onSurfaceVariant,
                  ),
                ),
                if (failed) ...<Widget>[
                  const SizedBox(height: 12),
                  Text(
                    context.tr('backendOutputHint'),
                    style: TextStyle(
                      fontSize: 12.5,
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 16),
                  _LogBox(lines: backend.logLines),
                  const SizedBox(height: 16),
                  Row(
                    children: <Widget>[
                      FilledButton.icon(
                        icon: const Icon(Icons.refresh, size: 18),
                        label: Text(context.tr('retry')),
                        onPressed: () => backend.start(),
                      ),
                      const SizedBox(width: 10),
                      OutlinedButton.icon(
                        icon: const Icon(Icons.delete_sweep_outlined, size: 18),
                        label: Text(context.tr('clearLogs')),
                        onPressed: backend.clearLog,
                      ),
                    ],
                  ),
                ] else ...<Widget>[
                  const SizedBox(height: 16),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: FilledButton.icon(
                      icon: const Icon(Icons.refresh, size: 18),
                      label: Text(context.tr('restart')),
                      onPressed: () => backend.start(),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _LogBox extends StatelessWidget {
  const _LogBox({required this.lines});

  final List<String> lines;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 260,
      width: double.infinity,
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(8),
      ),
      padding: const EdgeInsets.all(12),
      child: lines.isEmpty
          ? Text(
              context.tr('waitingBackendOutput'),
              style: monoStyle(color: Colors.white38),
            )
          : ListView.builder(
              itemCount: lines.length,
              itemBuilder: (context, index) => SelectableText(
                lines[index],
                style: monoStyle(color: const Color(0xFFD4D4D4)),
              ),
            ),
    );
  }
}
