/// iPod 设置：设备身份、磁盘格式、固件版本、容量和名称修改。
library;

import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';

import '../l10n/app_localizations.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../api/models.dart';
import '../services/file_picker.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';

@visibleForTesting
({String title, String text})? deviceNotFoundNotice(
  DeviceInfo info,
  AppLocalizations l10n, {
  required bool windows,
}) {
  final notFound =
      !info.connected ||
      isDeviceNotFoundMessage(info.error) ||
      isDeviceNotFoundMessage(info.hint);
  if (!notFound) return null;
  return (
    title: l10n.deviceNotFoundTitle(),
    text: l10n.deviceNotFoundHint(windows: windows),
  );
}

class IpodSettingsPage extends StatefulWidget {
  const IpodSettingsPage({super.key});

  @override
  State<IpodSettingsPage> createState() => _IpodSettingsPageState();
}

class _IpodSettingsPageState extends State<IpodSettingsPage> {
  late final AppState _state = context.read<AppState>();
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    _state.refreshSignal.addListener(_onJobFinished);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      unawaited(_state.refreshDevice());
    });
  }

  @override
  void dispose() {
    _state.refreshSignal.removeListener(_onJobFinished);
    super.dispose();
  }

  void _onJobFinished() {
    if (mounted) unawaited(_state.refreshDevice());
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

  Future<void> _rename(DeviceInfo info) async {
    final identity = info.identity;
    if (identity == null) return;
    final controller = TextEditingController(text: identity.name);
    final name = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const AppText('修改 iPod 名称'),
        content: SizedBox(
          width: 460,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              TextField(
                controller: controller,
                autofocus: true,
                maxLength: 120,
                decoration: InputDecoration(labelText: context.ui('iPod 名称')),
                onSubmitted: (value) => Navigator.of(ctx).pop(value.trim()),
              ),
              const SizedBox(height: 10),
              const Notice(
                icon: Icons.warning_amber_outlined,
                text: '修改名称会重写 iPod 音乐数据库。执行期间请勿拔出设备。',
                color: StatusColors.warn,
              ),
            ],
          ),
        ),
        actions: <Widget>[
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const AppText('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(controller.text.trim()),
            child: const AppText('确认修改'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (name == null || name.isEmpty || name == identity.name || !mounted) {
      return;
    }

    setState(() => _submitting = true);
    try {
      final jobId = await _state.api.renameDevice(name);
      _toast(jobId.isEmpty ? 'iPod 名称没有变化。' : '已加入队列：修改 iPod 名称');
      await _state.refreshNow();
    } catch (e) {
      _toast(e.toString(), error: true);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final busy = _submitting || (state.jobs?.hasWork ?? false);
    return Stack(
      children: <Widget>[
        ListView(
          padding: const EdgeInsets.all(18),
          children: <Widget>[
            SectionTitle(
              title: 'iPod 设置',
              subtitle: '设备身份、磁盘格式与存储空间',
              action: IconButton(
                icon: const Icon(Icons.refresh, size: 20),
                tooltip: context.ui('重新读取'),
                onPressed: state.loading ? null : state.refreshDevice,
              ),
            ),
            const SizedBox(height: 8),
            if (state.loading && state.device == null)
              const LoadingLine(text: '正在读取 iPod 信息…')
            else
              _DeviceDetails(info: state.device, busy: busy, onRename: _rename),
            const SizedBox(height: 14),
            _QueueControls(snapshot: state.jobs),
            const SizedBox(height: 14),
            const _DeviceContentManager(),
          ],
        ),
        if (_submitting)
          const Positioned(
            top: 0,
            left: 0,
            right: 0,
            child: LinearProgressIndicator(minHeight: 2),
          ),
      ],
    );
  }
}

class _QueueControls extends StatefulWidget {
  const _QueueControls({required this.snapshot});

  final JobsSnapshot? snapshot;

  @override
  State<_QueueControls> createState() => _QueueControlsState();
}

class _QueueControlsState extends State<_QueueControls> {
  bool _busy = false;

  Future<void> _refresh() async {
    await context.read<AppState>().refreshNow();
  }

  Future<void> _cancelQueued() async {
    final snapshot = widget.snapshot;
    if (snapshot == null || snapshot.queued == 0) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(ctx.tr('queueCancelTitle')),
        content: Text(ctx.tr('queueCancelBody', {'count': snapshot.queued})),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(ctx.tr('queueKeep')),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: Text(ctx.tr('queueCancelConfirm')),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    setState(() => _busy = true);
    try {
      final message = await context.read<AppState>().api.cancelQueuedJobs();
      if (mounted) _toast(message);
      await _refresh();
    } catch (error) {
      if (mounted) _toast(error.toString(), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _toast(String text, {bool error = false}) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: AppText(text),
        backgroundColor: error ? StatusColors.error : null,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final snapshot = widget.snapshot;
    final running = snapshot?.running;
    final queuedJobs = snapshot?.queuedJobs ?? const <JobInfo>[];
    final queued = snapshot?.queued ?? 0;

    return InfoCard(
      title: '任务队列',
      subtitle: 'iPod 读写、导入、同步和转换任务统一按顺序执行。卡顿时可取消尚未开始的排队任务。',
      trailing: IconButton(
        icon: const Icon(Icons.refresh, size: 19),
        tooltip: context.ui('刷新任务队列'),
        onPressed: _busy ? null : _refresh,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (running != null)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.sync),
              title: Text(
                context.tr('queueRunning', {
                  'title': context.l10n.jobTitle(running),
                }),
              ),
              subtitle: Text(
                context.l10n.jobStage(running),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              trailing: TextButton(
                onPressed: _busy
                    ? null
                    : () async {
                        setState(() => _busy = true);
                        try {
                          final message = await context
                              .read<AppState>()
                              .api
                              .cancelJob(running.id);
                          if (mounted) _toast(message);
                          await _refresh();
                        } catch (error) {
                          if (mounted) _toast(error.toString(), error: true);
                        } finally {
                          if (mounted) setState(() => _busy = false);
                        }
                      },
                child: Text(context.tr('queueStopCurrent')),
              ),
            )
          else
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.check_circle_outline),
              title: Text(context.tr('queueNoRunning')),
            ),
          const Divider(height: 8),
          Row(
            children: [
              Icon(
                queued > 0 ? Icons.schedule : Icons.done_all,
                size: 20,
                color: queued > 0 ? StatusColors.warn : StatusColors.ok,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  queued > 0
                      ? context.tr('queueQueuedCount', {'count': queued})
                      : context.tr('queueNoWaiting'),
                ),
              ),
              OutlinedButton.icon(
                onPressed: _busy || queued == 0 ? null : _cancelQueued,
                icon: const Icon(Icons.clear_all, size: 17),
                label: Text(context.tr('queueCancel')),
              ),
            ],
          ),
          if (queuedJobs.isNotEmpty) ...[
            const SizedBox(height: 8),
            for (final job in queuedJobs.take(5))
              Padding(
                padding: const EdgeInsets.only(left: 28, top: 3),
                child: Text(
                  '• ${context.l10n.jobTitle(job)}',
                  style: Theme.of(context).textTheme.bodySmall,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
          ],
          if (queued > queuedJobs.length)
            Padding(
              padding: const EdgeInsets.only(left: 28, top: 4),
              child: Text(
                context.tr('queueMore', {'count': queued - queuedJobs.length}),
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
        ],
      ),
    );
  }
}

enum _ContentKind {
  contacts('contacts', 'contentContacts', Icons.contacts_outlined),
  calendars('calendars', 'contentCalendars', Icons.calendar_month_outlined),
  tasks('tasks', 'contentTasks', Icons.task_alt_outlined),
  notes('notes', 'contentNotes', Icons.note_alt_outlined);

  const _ContentKind(this.apiValue, this.labelKey, this.icon);
  final String apiValue;
  final String labelKey;
  final IconData icon;
}

class _DeviceContentManager extends StatefulWidget {
  const _DeviceContentManager();

  @override
  State<_DeviceContentManager> createState() => _DeviceContentManagerState();
}

class _DeviceContentManagerState extends State<_DeviceContentManager> {
  final _picker = FilePickerService();
  final _selected = <String>{};
  _ContentKind _kind = _ContentKind.contacts;
  Map<String, dynamic> _data = const {};
  bool _loading = false;

  ApiClient get _api => context.read<AppState>().api;
  List<Map<String, dynamic>> get _items =>
      ((_data['items'] as Map?)?[_kind.apiValue] as List? ?? const [])
          .map((item) => Map<String, dynamic>.from(item as Map))
          .toList();

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  void _message(String text) => ScaffoldMessenger.of(
    context,
  ).showSnackBar(SnackBar(content: AppText(text)));

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final data = await _api.deviceContent();
      if (mounted) setState(() => _data = data);
    } catch (error) {
      if (mounted) _message(error.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _import() async {
    final l10n = context.l10n;
    final paths = await _picker.pickDeviceContentFiles(_kind.apiValue);
    if (paths.isEmpty) return;
    try {
      final preview = await _api.deviceContentImportPreview(
        _kind.apiValue,
        paths,
      );
      if (!mounted) return;
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(
            context.tr('confirmImportNamed', {
              'kind': context.tr(_kind.labelKey),
            }),
          ),
          content: Text(
            context.tr('writeFilesSummary', {
              'count': preview['count'],
              'size': preview['size_text'],
            }),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const AppText('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const AppText('确认导入'),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
      await _api.importDeviceContent(_kind.apiValue, paths);
      _message(
        l10n.localizedJobTitle(
          raw: '',
          key: 'jobTitleImportDeviceContent',
          args: {'count': preview['count'] ?? paths.length},
        ),
      );
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _createNote() async {
    final title = TextEditingController();
    final content = TextEditingController();
    final submitted = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const AppText('新建备忘录'),
        content: SizedBox(
          width: 480,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: title,
                autofocus: true,
                decoration: InputDecoration(labelText: context.ui('标题')),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: content,
                minLines: 5,
                maxLines: 10,
                decoration: InputDecoration(
                  labelText: context.ui('内容'),
                  alignLabelWithHint: true,
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const AppText('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const AppText('创建'),
          ),
        ],
      ),
    );
    if (submitted == true) {
      try {
        await _api.createIpodNote(title.text, content.text);
        _message('已加入队列：创建备忘录');
      } catch (error) {
        _message(error.toString());
      }
    }
    title.dispose();
    content.dispose();
  }

  Future<void> _editItem(Map<String, dynamic> item) async {
    final l10n = context.l10n;
    final id = item['id']?.toString() ?? '';
    if (id.isEmpty) return;
    try {
      final data = await _api.readDeviceContentItem(_kind.apiValue, id);
      if (!mounted) return;
      final content = TextEditingController(
        text: data['content']?.toString() ?? '',
      );
      final name = TextEditingController(
        text: data['name']?.toString() ?? item['name']?.toString() ?? '',
      );
      final submitted = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(
            context.tr('editNamed', {'kind': context.tr(_kind.labelKey)}),
          ),
          content: SizedBox(
            width: 560,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: name,
                  decoration: InputDecoration(labelText: context.ui('文件名')),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: content,
                  autofocus: true,
                  minLines: 12,
                  maxLines: 24,
                  decoration: InputDecoration(
                    labelText: context.ui(
                      _kind == _ContentKind.notes ? '内容' : '文件内容',
                    ),
                    alignLabelWithHint: true,
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const AppText('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const AppText('保存'),
            ),
          ],
        ),
      );
      if (submitted == true && content.text.trim().isNotEmpty) {
        await _api.editDeviceContent(
          _kind.apiValue,
          id,
          content.text,
          name.text,
        );
        _message(
          l10n.localizedJobTitle(
            raw: '',
            key: 'jobTitleEditDeviceContent',
            args: {'kind': l10n.text(_kind.labelKey), 'name': name.text},
          ),
        );
      }
      content.dispose();
      name.dispose();
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _delete() async {
    if (_selected.isEmpty) return;
    final l10n = context.l10n;
    final selectedCount = _selected.length;
    try {
      final preview = await _api.deviceContentDeletePreview(
        _kind.apiValue,
        _selected.toList(),
      );
      if (!mounted) return;
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(
            context.tr('confirmDeleteNamed', {
              'kind': context.tr(_kind.labelKey),
            }),
          ),
          content: Text(
            context.tr('permanentDeleteFilesSummary', {
              'count': preview['count'],
              'size': preview['size_text'],
            }),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const AppText('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const AppText('确认删除'),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
      await _api.deleteDeviceContent(
        _kind.apiValue,
        _selected.toList(),
        previewId: preview['preview_id'].toString(),
      );
      _selected.clear();
      _message(
        l10n.localizedJobTitle(
          raw: '',
          key: 'jobTitleDeleteDeviceContent',
          args: {'count': preview['count'] ?? selectedCount},
        ),
      );
    } catch (error) {
      _message(error.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final supported = _data['supported'] == true;
    return InfoCard(
      title: '个人信息',
      subtitle: '通讯录、日历、待办事项和 Notes 备忘录',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (_data.isNotEmpty && !supported) ...[
            const SizedBox(height: 10),
            Notice(
              icon: Icons.block_outlined,
              text: _data['reason']?.toString() ?? '当前型号不支持。',
            ),
          ],
          const SizedBox(height: 12),
          SegmentedButton<_ContentKind>(
            segments: [
              for (final kind in _ContentKind.values)
                ButtonSegment(
                  value: kind,
                  icon: Icon(kind.icon),
                  label: Text(context.tr(kind.labelKey)),
                ),
            ],
            selected: {_kind},
            onSelectionChanged: (value) => setState(() {
              _kind = value.first;
              _selected.clear();
            }),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              FilledButton.icon(
                onPressed: supported && !_loading
                    ? (_kind == _ContentKind.notes ? _createNote : _import)
                    : null,
                icon: const Icon(Icons.add),
                label: AppText(
                  _kind == _ContentKind.notes
                      ? '新建备忘录'
                      : context.tr('importMedia', {
                          'media': context.tr(_kind.labelKey),
                        }),
                ),
              ),
              const SizedBox(width: 8),
              IconButton(
                onPressed: _loading ? null : _load,
                icon: const Icon(Icons.refresh),
                tooltip: context.ui('重新读取'),
              ),
              const Spacer(),
              if (_selected.isNotEmpty)
                OutlinedButton.icon(
                  onPressed: _delete,
                  icon: const Icon(Icons.delete_outline),
                  label: Text(
                    context.tr('deleteCount', {'count': _selected.length}),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          if (_items.isEmpty && !_loading)
            Text(
              context.tr('emptyMedia', {'media': context.tr(_kind.labelKey)}),
              style: Theme.of(context).textTheme.bodySmall,
            )
          else
            ..._items.map((item) {
              final id = item['id'].toString();
              return ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: Checkbox(
                  value: _selected.contains(id),
                  onChanged: supported
                      ? (_) => setState(() {
                          _selected.contains(id)
                              ? _selected.remove(id)
                              : _selected.add(id);
                        })
                      : null,
                ),
                title: AppText(item['name'].toString()),
                subtitle: AppText(item['size_text'].toString()),
                trailing: IconButton(
                  icon: const Icon(Icons.edit_outlined),
                  tooltip: context.tr('editNamed', {
                    'kind': context.tr(_kind.labelKey),
                  }),
                  onPressed: supported ? () => _editItem(item) : null,
                ),
                onTap: supported
                    ? () => setState(() {
                        _selected.contains(id)
                            ? _selected.remove(id)
                            : _selected.add(id);
                      })
                    : null,
              );
            }),
          if ((_data['note']?.toString() ?? '').isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: AppText(
                _data['note'].toString(),
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
        ],
      ),
    );
  }
}

class _DeviceDetails extends StatelessWidget {
  const _DeviceDetails({
    required this.info,
    required this.busy,
    required this.onRename,
  });

  final DeviceInfo? info;
  final bool busy;
  final ValueChanged<DeviceInfo> onRename;

  @override
  Widget build(BuildContext context) {
    final data = info;
    if (data == null) {
      return const Notice(icon: Icons.info_outline, text: '还没有设备信息，请刷新。');
    }
    final notFound = deviceNotFoundNotice(
      data,
      context.l10n,
      windows: Platform.isWindows,
    );
    if (notFound != null) {
      return Notice(
        icon: Icons.usb_off,
        title: notFound.title,
        text: notFound.text,
        alreadyLocalized: true,
      );
    }
    final identity = data.identity;
    if (identity == null) {
      return const Notice(icon: Icons.error_outline, text: '设备身份信息不完整。');
    }
    final storage = data.storage;

    return Column(
      children: <Widget>[
        if (data.error.isNotEmpty) ...<Widget>[
          Notice(icon: Icons.info_outline, title: data.error, text: data.hint),
          const SizedBox(height: 14),
        ],
        InfoCard(
          title: identity.name.isEmpty ? 'iPod' : identity.name,
          subtitle: identity.displayName,
          trailing: IconButton(
            icon: const Icon(Icons.edit_outlined, size: 19),
            tooltip: context.ui(
              data.canEdit('name') ? '修改 iPod 名称' : '当前设备不能修改名称',
            ),
            onPressed: busy || !data.canEdit('name')
                ? null
                : () => onRename(data),
          ),
          rows: <InfoRow>[
            InfoRow('型号', _value(identity.modelNumber)),
            InfoRow('序列号', _value(identity.serial), note: '硬件信息，只读'),
            InfoRow(
              '磁盘格式',
              _value(identity.diskFormat),
              note: identity.filesystem,
            ),
            InfoRow('iPod 版本', _value(identity.firmware)),
            InfoRow(
              '实际电量',
              identity.batteryPercent == null
                  ? '不可用'
                  : '${identity.batteryPercent}%',
              note: identity.batteryPercent == null
                  ? Platform.isWindows
                        ? '这台 iPod 当前未向 Windows 提供电量数据'
                        : '这台 iPod 当前未向 macOS 提供电量数据'
                  : identity.batteryStatus,
            ),
            InfoRow('挂载点', _value(identity.mountPoint), mono: true),
          ],
        ),
        if (storage != null) ...<Widget>[
          const SizedBox(height: 14),
          _StorageCard(storage: storage),
        ],
        if (data.content != null) ...<Widget>[
          const SizedBox(height: 14),
          _ContentCard(content: data.content!),
        ],
      ],
    );
  }

  static String _value(String value) => value.isEmpty ? '未知' : value;
}

class _StorageCard extends StatelessWidget {
  const _StorageCard({required this.storage});

  final DeviceStorage storage;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InfoCard(
      title: '存储空间',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Wrap(
            spacing: 34,
            runSpacing: 12,
            children: <Widget>[
              Stat('总容量', storage.totalText),
              Stat('可用容量', storage.freeText, color: StatusColors.ok),
              Stat('已用容量', storage.usedText),
              Stat('音乐占用', storage.musicText),
            ],
          ),
          const SizedBox(height: 14),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: storage.fraction,
              minHeight: 8,
              backgroundColor: scheme.surfaceContainerHighest,
            ),
          ),
          const SizedBox(height: 7),
          Text(
            context.tr('storageUsedPercent', {
              'percent': storage.usedPercent.toStringAsFixed(1),
            }),
            style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant),
          ),
        ],
      ),
    );
  }
}

class _ContentCard extends StatelessWidget {
  const _ContentCard({required this.content});

  final DeviceContent content;

  @override
  Widget build(BuildContext context) => InfoCard(
    title: '内容统计',
    child: Wrap(
      spacing: 30,
      runSpacing: 12,
      children: <Widget>[
        Stat('曲目', '${content.tracks}', unit: '首'),
        Stat('专辑', '${content.albums}', unit: '张'),
        Stat('艺人', '${content.artists}', unit: '位'),
        Stat('播放列表', '${content.playlists}', unit: '个'),
        Stat('总时长', content.durationText),
      ],
    ),
  );
}
