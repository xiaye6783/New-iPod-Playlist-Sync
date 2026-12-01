import 'dart:async';
import 'dart:io';

import 'package:desktop_drop/desktop_drop.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../services/file_picker.dart';
import '../services/media_playback.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

enum _MediaKind {
  photo(
    'photo',
    '照片',
    Icons.photo_outlined,
    Icons.add_photo_alternate_outlined,
  ),
  video('video', '视频', Icons.video_library_outlined, Icons.video_call_outlined);

  const _MediaKind(this.apiValue, this.label, this.icon, this.addIcon);
  final String apiValue;
  final String label;
  final IconData icon;
  final IconData addIcon;
}

class IpodPhotosPage extends StatefulWidget {
  const IpodPhotosPage({super.key});

  @override
  State<IpodPhotosPage> createState() => _IpodPhotosPageState();
}

class _IpodPhotosPageState extends State<IpodPhotosPage> {
  final _picker = FilePickerService();
  final _selected = <String>{};
  List<Map<String, dynamic>> _items = [];
  Map<String, dynamic> _capabilities = const {};
  _MediaKind _kind = _MediaKind.photo;
  String _note = '';
  bool _loading = false;

  ApiClient get _api => context.read<AppState>().api;
  Map<String, dynamic> get _capability => Map<String, dynamic>.from(
    _capabilities[_kind.apiValue] as Map? ?? const {},
  );
  bool get _supported => _capability['supported'] == true;
  String get _unsupportedReason =>
      _capability['reason']?.toString() ?? '当前 iPod 不支持此功能。';

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final json = await _api.photos(kind: _kind.apiValue);
      if (!mounted) return;
      setState(() {
        _items = (json['items'] as List? ?? const [])
            .map((item) => Map<String, dynamic>.from(item as Map))
            .toList();
        _capabilities = Map<String, dynamic>.from(
          json['capabilities'] as Map? ?? const {},
        );
        _note = json['note']?.toString() ?? '';
      });
    } catch (error) {
      if (mounted) _message(error.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _changeKind(Set<_MediaKind> selection) {
    if (selection.isEmpty || selection.first == _kind) return;
    setState(() {
      _kind = selection.first;
      _selected.clear();
      _items = [];
    });
    unawaited(_load());
  }

  void _message(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _import([List<String>? incoming]) async {
    if (!_supported) {
      _message(_unsupportedReason);
      return;
    }
    final paths =
        incoming ?? await _picker.pickMediaFiles(kind: _kind.apiValue);
    if (paths.isEmpty) return;
    try {
      final preview = await _api.photoImportPreview(
        paths,
        kind: _kind.apiValue,
      );
      if (!mounted) return;
      var conflictPolicy = 'skip';
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('确认导入${_kind.label}'),
          content: StatefulBuilder(
            builder: (context, setLocal) {
              final conflicts =
                  (preview['conflicts'] as List<dynamic>? ?? const []);
              return Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${preview['count']} 个文件，${preview['size_text']}\n\n${preview['note']}',
                  ),
                  if (conflicts.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text(
                      '发现 ${conflicts.length} 个冲突文件：按 SHA-256 优先检查，文件名作为补充检查。',
                    ),
                    const SizedBox(height: 8),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(value: 'skip', label: Text('跳过冲突项')),
                        ButtonSegment(value: 'replace', label: Text('替换冲突项')),
                      ],
                      selected: {conflictPolicy},
                      onSelectionChanged: (value) => setLocal(() {
                        conflictPolicy = value.first;
                      }),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      conflicts
                          .take(5)
                          .map((item) => '${item['name']}：${item['reason']}')
                          .join('\n'),
                      style: const TextStyle(fontSize: 11.5),
                    ),
                  ],
                ],
              );
            },
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('确认导入'),
            ),
          ],
        ),
      );
      if (ok == true) {
        await _api.importPhotos(
          paths,
          kind: _kind.apiValue,
          conflictPolicy: conflictPolicy,
        );
        _message('已加入队列：导入${_kind.label}');
      }
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _delete() async {
    if (_selected.isEmpty || !_supported) return;
    try {
      final preview = await _api.photoDeletePreview(
        _selected.toList(),
        kind: _kind.apiValue,
      );
      if (!mounted) return;
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('确认删除${_kind.label}'),
          content: Text(
            '将删除 ${preview['count']} 个文件，释放 ${preview['size_text']}。此操作不可撤销。',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('确认删除'),
            ),
          ],
        ),
      );
      if (ok == true) {
        await _api.deletePhotos(
          _selected.toList(),
          kind: _kind.apiValue,
          previewId: preview['preview_id'].toString(),
        );
        _selected.clear();
        _message('已加入队列：删除${_kind.label}');
      }
    } catch (error) {
      _message(error.toString());
    }
  }

  @override
  Widget build(BuildContext context) => DropTarget(
    onDragDone: _supported
        ? (detail) =>
              unawaited(_import(detail.files.map((file) => file.path).toList()))
        : null,
    child: ListView(
      padding: const EdgeInsets.all(18),
      children: [
        SectionTitle(
          title: 'iPod 相册',
          subtitle: '分别管理照片与视频文件',
          action: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                onPressed: _loading ? null : _load,
                icon: const Icon(Icons.refresh),
                tooltip: '重新读取',
              ),
              FilledButton.icon(
                onPressed: _loading || !_supported ? null : () => _import(),
                icon: Icon(_kind.addIcon),
                label: Text('导入${_kind.label}'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Align(
          alignment: Alignment.centerLeft,
          child: SegmentedButton<_MediaKind>(
            segments: [
              for (final kind in _MediaKind.values)
                ButtonSegment(
                  value: kind,
                  icon: Icon(kind.icon),
                  label: Text(kind.label),
                ),
            ],
            selected: {_kind},
            onSelectionChanged: _changeKind,
          ),
        ),
        const SizedBox(height: 12),
        if (_capabilities.isNotEmpty && !_supported)
          Notice(
            icon: Icons.block_outlined,
            title: '此型号不支持${_kind.label}功能',
            text: _unsupportedReason,
          ),
        if (_supported && _note.isNotEmpty)
          Notice(icon: Icons.info_outline, text: _note),
        const SizedBox(height: 8),
        if (_selected.isNotEmpty)
          Align(
            alignment: Alignment.centerRight,
            child: FilledButton.icon(
              onPressed: _delete,
              icon: const Icon(Icons.delete_outline),
              label: Text('删除 ${_selected.length} 个'),
            ),
          ),
        if (_supported && _items.isEmpty && !_loading)
          Notice(
            icon: _kind.icon,
            title: '还没有${_kind.label}',
            text: Platform.isWindows
                ? '可以从文件资源管理器拖入文件，或点击右上角导入。'
                : '可以从 Finder 拖入文件，或点击右上角导入。',
          )
        else
          ..._items.map((item) {
            final id = item['id'].toString();
            final path = item['path']?.toString() ?? '';
            return ListTile(
              leading: Checkbox(
                value: _selected.contains(id),
                onChanged: (_) => setState(() {
                  _selected.contains(id)
                      ? _selected.remove(id)
                      : _selected.add(id);
                }),
              ),
              title: Text(item['name'].toString()),
              subtitle: Text('${item['kind']} · ${item['size_text']}'),
              trailing: IconButton(
                icon: Icon(
                  _kind == _MediaKind.video
                      ? Icons.play_arrow
                      : Icons.open_in_new,
                ),
                tooltip: _kind == _MediaKind.video ? '播放视频' : '打开照片',
                visualDensity: VisualDensity.compact,
                onPressed: path.isEmpty
                    ? null
                    : () =>
                          context.read<MediaPlaybackController?>()?.open(path),
              ),
              onTap: () => setState(() {
                _selected.contains(id)
                    ? _selected.remove(id)
                    : _selected.add(id);
              }),
            );
          }),
      ],
    ),
  );
}
