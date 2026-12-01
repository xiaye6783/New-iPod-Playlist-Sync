/// 各音乐平台的账号管理。
library;

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/qr_login_dialog.dart';

class AccountPage extends StatefulWidget {
  const AccountPage({super.key});

  @override
  State<AccountPage> createState() => _AccountPageState();
}

class _AccountPageState extends State<AccountPage> {
  List<AccountItem>? _accounts;
  List<AccountItem>? _qqAccounts;
  String? _error;
  bool _busy = false;

  ApiClient get _api => context.read<AppState>().api;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => unawaited(_loadAll()));
  }

  Future<void> _loadAll() async {
    if (!mounted) return;
    setState(() => _busy = true);
    try {
      final results = await Future.wait(<Future<dynamic>>[
        _api.accounts(),
        _api.accounts(platform: MusicPlatform.qqmusic),
      ]);
      if (!mounted) return;
      setState(() {
        _accounts = results[0];
        _qqAccounts = results[1];
        _error = null;
      });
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
        content: Text(message),
        backgroundColor: error ? StatusColors.error : null,
      ),
    );
  }

  Future<void> _run(Future<String> Function() action) async {
    setState(() => _busy = true);
    try {
      _toast(await action());
      await _loadAll();
      if (mounted) await context.read<AppState>().refreshNow();
    } catch (e) {
      _toast(e.toString(), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _login(MusicPlatform platform) async {
    final ok = await showLoginDialog(context, _api, platform: platform);
    if (ok) {
      _toast('${platform.label}登录成功');
      await _loadAll();
    }
  }

  Future<bool> _confirm(String title, String body) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Text(body, style: const TextStyle(height: 1.6)),
        actions: <Widget>[
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('移除'),
          ),
        ],
      ),
    );
    return result ?? false;
  }

  @override
  Widget build(BuildContext context) => Stack(
    children: <Widget>[
      ListView(
        padding: const EdgeInsets.all(18),
        children: <Widget>[
          const SectionTitle(title: '账号', subtitle: '各平台账号和登录状态分开管理，切换不会互相覆盖'),
          if (_error != null)
            Notice(
              icon: Icons.error_outline,
              title: '账号信息读取失败',
              text: _error!,
              color: StatusColors.error,
              action: TextButton(onPressed: _loadAll, child: const Text('重试')),
            ),
          const SizedBox(height: 8),
          const SectionTitle(title: '网易云音乐账号'),
          _AccountSection(
            platform: MusicPlatform.netease,
            accounts: _accounts,
            busy: _busy,
            onLogin: () => _login(MusicPlatform.netease),
            onUse: (uid) => _run(() => _api.useAccount(uid)),
            onRemove: (uid, nickname) async {
              if (await _confirm('移除账号', '确定要移除「$nickname」的网易云音乐登录信息吗？')) {
                await _run(() => _api.removeAccount(uid));
              }
            },
          ),
          const SizedBox(height: 26),
          const SectionTitle(title: 'QQ 音乐账号'),
          _AccountSection(
            platform: MusicPlatform.qqmusic,
            accounts: _qqAccounts,
            busy: _busy,
            onLogin: () => _login(MusicPlatform.qqmusic),
            onUse: (uid) => _run(
              () => _api.useAccount(uid, platform: MusicPlatform.qqmusic),
            ),
            onRemove: (uid, nickname) async {
              if (await _confirm(
                '移除 QQ 音乐账号',
                '确定要移除「$nickname」的 QQ 音乐登录信息吗？',
              )) {
                await _run(
                  () =>
                      _api.removeAccount(uid, platform: MusicPlatform.qqmusic),
                );
              }
            },
          ),
          const SizedBox(height: 30),
          const SectionTitle(title: '平台下载限制', subtitle: '平台内搜索会显示会员或权限要求'),
          InfoCard(
            child: const Text(
              '歌曲是否需要会员或购买权限由对应平台返回并显示。应用不会通过第三方网站绕过会员、购买限制或 DRM。',
              style: TextStyle(fontSize: 12.5, height: 1.5),
            ),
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

class _AccountSection extends StatelessWidget {
  const _AccountSection({
    required this.platform,
    required this.accounts,
    required this.busy,
    required this.onLogin,
    required this.onUse,
    required this.onRemove,
  });

  final MusicPlatform platform;
  final List<AccountItem>? accounts;
  final bool busy;
  final VoidCallback onLogin;
  final void Function(int uid) onUse;
  final void Function(int uid, String nickname) onRemove;

  @override
  Widget build(BuildContext context) {
    final list = accounts;
    if (list == null) return const LoadingLine(text: '正在读取账号…');
    final active = list.where((a) => a.active).firstOrNull;
    return InfoCard(
      title: active == null ? '未登录' : active.nickname,
      subtitle: active == null
          ? '还没有登录${platform.label}账号，很多功能用不了'
          : 'uid ${active.uid}${active.vip ? ' · VIP' : ' · 普通用户'}',
      trailing: FilledButton.icon(
        icon: const Icon(Icons.qr_code_2, size: 17),
        label: Text(active == null ? '扫码登录' : '登录新账号'),
        onPressed: busy ? null : onLogin,
      ),
      child: list.isEmpty
          ? const SizedBox.shrink()
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                const SizedBox(height: 4),
                const Text('已登录的账号', style: TextStyle(fontSize: 12.5)),
                const SizedBox(height: 8),
                for (final account in list)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    child: Row(
                      children: <Widget>[
                        Dot(
                          account.active ? StatusColors.ok : StatusColors.idle,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            '${account.nickname}${account.vip ? '（VIP）' : ''}${account.active ? '  ← 当前' : ''}',
                            style: const TextStyle(fontSize: 13),
                          ),
                        ),
                        if (!account.active)
                          TextButton(
                            onPressed: busy ? null : () => onUse(account.uid),
                            child: const Text('切换'),
                          ),
                        IconButton(
                          icon: const Icon(Icons.close, size: 16),
                          tooltip: '移除这个账号',
                          onPressed: busy
                              ? null
                              : () => onRemove(account.uid, account.nickname),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
    );
  }
}
