/// 顶部常驻状态条：设备 / 账号 / 服务 / 作业。
///
/// 设计要点：**任何异常都要能一眼看出来，并且能点开看原因**。
/// 只显示一个红点而不说为什么，用户只会来问"为什么红了"。
///
/// 作业那一段尤其重要：后端是全局串行的，用户点了下载之后很可能
/// 前面还排着别的活。不显示"排队中"，用户只会觉得"点了没反应"。
library;

import 'package:flutter/material.dart';

import '../api/models.dart';
import '../l10n/app_localizations.dart';
import '../theme.dart';
import 'common.dart';

class TopStatusBar extends StatelessWidget {
  const TopStatusBar({
    super.key,
    required this.status,
    this.platformStatus,
    required this.error,
    this.jobs,
    this.onJobsTap,
    this.onRefresh,
  });

  final AppStatus? status;
  final PlatformLoginStatus? platformStatus;
  final String? error;
  final JobsSnapshot? jobs;
  final VoidCallback? onJobsTap;
  final VoidCallback? onRefresh;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final data = status;
    final queue = jobs;
    final localizedError = error == null ? null : context.ui(error!);

    return Container(
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLowest,
        border: Border(bottom: BorderSide(color: scheme.outlineVariant)),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      child: SingleChildScrollView(
        key: const ValueKey<String>('top-status-scroll'),
        scrollDirection: Axis.horizontal,
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            _Chip(
              color: data == null
                  ? StatusColors.idle
                  : (data.ipod.detecting
                        ? StatusColors.idle
                        : (data.ipod.connected
                              ? StatusColors.ok
                              : StatusColors.error)),
              label: 'iPod',
              value: data == null
                  ? context.tr('reading')
                  : _ipodSummary(context, data.ipod),
              tooltip: data == null ? null : context.ui(data.ipod.hint),
            ),
            ..._accountChips(context),
            if (localizedError != null) ...<Widget>[
              const SizedBox(width: 16),
              Tooltip(
                message: localizedError,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 280),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: <Widget>[
                      const Icon(
                        Icons.error_outline,
                        size: 16,
                        color: StatusColors.error,
                      ),
                      const SizedBox(width: 4),
                      Flexible(
                        child: AppText(
                          localizedError,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 12,
                            color: StatusColors.error,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
            const SizedBox(width: 16),
            _JobsChip(snapshot: queue, onTap: onJobsTap),
            const SizedBox(width: 6),
            IconButton(
              icon: const Icon(Icons.refresh, size: 18),
              tooltip: context.tr('refreshStatus'),
              onPressed: onRefresh,
              visualDensity: VisualDensity.compact,
            ),
          ],
        ),
      ),
    );
  }

  String _ipodSummary(BuildContext context, IpodStatus ipod) {
    if (ipod.detecting) return context.tr('detecting');
    if (!ipod.connected) return context.tr('notConnected');
    return <String>[
      if (ipod.name.isNotEmpty) ipod.name,
      context.tr('trackCount', {'count': ipod.tracks}),
      if (ipod.freeText.isNotEmpty)
        context.tr('remaining', {'value': ipod.freeText}),
    ].join(' · ');
  }

  List<Widget> _accountChips(BuildContext context) {
    final result = <Widget>[];
    const labels = {'netease': '网易云音乐', 'qqmusic': 'QQ 音乐'};
    for (final entry in labels.entries) {
      final account = platformStatus?.accounts[entry.key];
      if (account?.loggedIn != true) continue;
      result.add(const SizedBox(width: 10));
      result.add(
        _Chip(
          color: StatusColors.ok,
          label: entry.value,
          value: account!.label,
        ),
      );
    }
    return result;
  }
}

/// 作业状态：跑着的显示标题 + 进度，排队的显示数量。
class _JobsChip extends StatelessWidget {
  const _JobsChip({required this.snapshot, this.onTap});

  final JobsSnapshot? snapshot;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final queue = snapshot;

    if (queue == null) {
      return AppText(
        context.tr('reading'),
        style: TextStyle(fontSize: 12.5, color: scheme.onSurfaceVariant),
      );
    }

    final running = queue.running;
    if (running == null && queue.queued == 0) {
      return AppText(
        context.tr('idle'),
        style: TextStyle(fontSize: 12.5, color: scheme.onSurfaceVariant),
      );
    }

    final label = running == null
        ? context.tr('queuedJobs', {'count': queue.queued})
        // ★ 带上**阶段名**：用户可能在别的页（歌单页、iPod 管理页）待着，
        //   而同步最长的那一段要几分钟。状态条上只写标题的话，那几分钟里
        //   他看到的是一动不动的"同步「xxx」"——这就是"以为卡住了"的来源。
        //   写上"写入 iPod"之后，一眼就知道它走到哪一步了。
        : (running.stage.isNotEmpty
              ? '${context.l10n.jobTitle(running)} · ${context.l10n.jobStage(running)}'
              : context.l10n.jobTitle(running));

    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(6),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            if (running != null) ...<Widget>[
              const SizedBox(
                width: 12,
                height: 12,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
              const SizedBox(width: 6),
            ] else ...<Widget>[
              const Dot(StatusColors.warn, size: 8),
              const SizedBox(width: 6),
            ],
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 280),
              child: AppText(
                label,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 12.5),
              ),
            ),
            if (running != null && running.total > 0) ...<Widget>[
              const SizedBox(width: 6),
              AppText(
                '${running.percent.toStringAsFixed(0)}%',
                style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip({
    required this.color,
    required this.label,
    required this.value,
    this.tooltip,
  });

  final Color color;
  final String label;
  final String value;
  final String? tooltip;

  @override
  Widget build(BuildContext context) {
    final text = Text.rich(
      TextSpan(
        children: <InlineSpan>[
          TextSpan(
            text: '${context.ui(label)} ',
            style: TextStyle(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
              fontSize: 12.5,
            ),
          ),
          TextSpan(
            text: value,
            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500),
          ),
        ],
      ),
      overflow: TextOverflow.ellipsis,
    );

    final row = Row(
      mainAxisSize: MainAxisSize.min,
      children: <Widget>[
        Dot(color),
        const SizedBox(width: 6),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 320),
          child: text,
        ),
      ],
    );

    final hint = tooltip == null ? null : context.ui(tooltip!);
    if (hint == null || hint.isEmpty) return row;
    return Tooltip(message: hint, child: row);
  }
}
