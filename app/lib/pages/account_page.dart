/// 各音乐平台的账号管理。
library;

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../l10n/app_localizations.dart';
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
        content: AppText(message),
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
    if (ok && mounted) {
      _toast(
        context.tr('loginSuccess', {
          'platform': context.tr(platform.translationKey),
        }),
      );
      await _loadAll();
    }
  }

  Future<bool> _confirm(String title, String body) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: AppText(title),
        content: AppText(body, style: const TextStyle(height: 1.6)),
        actions: <Widget>[
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: AppText(context.tr('cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: AppText(context.tr('remove')),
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
          SectionTitle(
            title: context.tr('account'),
            subtitle: context.tr('accountSubtitle'),
          ),
          if (_error != null)
            Notice(
              icon: Icons.error_outline,
              title: context.tr('accountReadFailed'),
              text: _error!,
              color: StatusColors.error,
              action: TextButton(
                onPressed: _loadAll,
                child: AppText(context.tr('retry')),
              ),
            ),
          const SizedBox(height: 8),
          SectionTitle(title: context.tr('neteaseAccount')),
          _AccountSection(
            platform: MusicPlatform.netease,
            accounts: _accounts,
            busy: _busy,
            onLogin: () => _login(MusicPlatform.netease),
            onUse: (uid) => _run(() => _api.useAccount(uid)),
            onRemove: (uid, nickname) async {
              if (await _confirm(
                context.tr('removeAccount'),
                context.tr('removeNeteaseConfirm', {'nickname': nickname}),
              )) {
                await _run(() => _api.removeAccount(uid));
              }
            },
          ),
          const SizedBox(height: 26),
          SectionTitle(title: context.tr('qqAccount')),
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
                context.tr('removeQqAccount'),
                context.tr('removeQqConfirm', {'nickname': nickname}),
              )) {
                await _run(
                  () =>
                      _api.removeAccount(uid, platform: MusicPlatform.qqmusic),
                );
              }
            },
          ),
          const SizedBox(height: 30),
          SectionTitle(
            title: context.tr('platformLimits'),
            subtitle: context.tr('platformLimitsSubtitle'),
          ),
          InfoCard(
            child: AppText(
              context.tr('platformLimitsBody'),
              style: const TextStyle(fontSize: 12.5, height: 1.5),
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
    if (list == null) return LoadingLine(text: context.tr('loadingAccounts'));
    final active = list.where((a) => a.active).firstOrNull;
    return InfoCard(
      title: active == null ? context.tr('notSignedIn') : active.nickname,
      subtitle: active == null
          ? context.tr('notSignedInPlatform', {
              'platform': context.tr(platform.translationKey),
            })
          : 'uid ${active.uid} · ${context.tr(active.vip ? 'vip' : 'standardUser')}',
      trailing: FilledButton.icon(
        icon: const Icon(Icons.qr_code_2, size: 17),
        label: AppText(context.tr(active == null ? 'qrSignIn' : 'signInNew')),
        onPressed: busy ? null : onLogin,
      ),
      child: list.isEmpty
          ? const SizedBox.shrink()
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                const SizedBox(height: 4),
                AppText(
                  context.tr('signedInAccounts'),
                  style: const TextStyle(fontSize: 12.5),
                ),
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
                          child: AppText(
                            '${account.nickname}${account.vip ? ' (VIP)' : ''}${account.active ? ' · ${context.tr('current')}' : ''}',
                            style: const TextStyle(fontSize: 13),
                          ),
                        ),
                        if (!account.active)
                          TextButton(
                            onPressed: busy ? null : () => onUse(account.uid),
                            child: AppText(context.tr('switchAccount')),
                          ),
                        IconButton(
                          icon: const Icon(Icons.close, size: 16),
                          tooltip: context.tr('removeThisAccount'),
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
