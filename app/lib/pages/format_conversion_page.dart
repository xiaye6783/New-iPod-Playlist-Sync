import 'dart:async';

import 'package:desktop_drop/desktop_drop.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../services/file_picker.dart';
import '../services/media_playback.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';
import '../widgets/track_metadata_dialog.dart';

class FormatConversionPage extends StatefulWidget {
  const FormatConversionPage({super.key});

  @override
  State<FormatConversionPage> createState() => _FormatConversionPageState();
}

class _FormatConversionPageState extends State<FormatConversionPage> {
  final _picker = FilePickerService();
  final _selected = <String>{};
  List<Map<String, dynamic>> _items = [];
  String _target = 'mp3';
  String _directory = '';
  String _ffmpegDetail = '';
  bool _ffmpegAvailable = false;
  bool _syncAfter = false;
  bool _loading = false;

  ApiClient get _api => context.read<AppState>().api;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  void _message(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final json = await _api.conversions();
      if (!mounted) return;
      setState(() {
        _items = (json['items'] as List? ?? const [])
            .map((item) => Map<String, dynamic>.from(item as Map))
            .toList();
        _directory = json['directory']?.toString() ?? '';
        _ffmpegAvailable = json['ffmpeg_available'] == true;
        _ffmpegDetail = json['ffmpeg_detail']?.toString() ?? '';
        _selected.removeWhere(
          (id) => !_items.any((item) => item['id'].toString() == id),
        );
      });
    } catch (error) {
      if (mounted) _message(error.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _convert([List<String>? incoming]) async {
    final paths = incoming ?? await _picker.pickConvertibleFiles();
    if (paths.isEmpty) return;
    try {
      final preview = await _api.conversionPreview(
        paths,
        target: _target,
        syncAfter: _syncAfter,
      );
      if (!mounted) return;
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('确认格式转换'),
          content: Text(
            '将 ${preview['count']} 个文件转换为 ${preview['target']}。'
            '${_syncAfter ? '\n转换完成后会继续同步到 iPod。' : ''}',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('开始转换'),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
      await _api.convertFiles(paths, target: _target, syncAfter: _syncAfter);
      if (mounted) await context.read<AppState>().refreshNow();
      _message('已加入队列，请到「进度」查看。');
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _sync() async {
    if (_selected.isEmpty) return;
    try {
      await _api.syncConversions(_selected.toList());
      if (mounted) await context.read<AppState>().refreshNow();
      _message('已加入队列，请到「进度」查看。');
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _delete() async {
    if (_selected.isEmpty) return;
    try {
      final preview = await _api.conversionDeletePreview(_selected.toList());
      if (!mounted) return;
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('确认删除转换文件'),
          content: Text(
            '将永久删除 ${preview['count']} 个文件，释放 ${preview['size_text']}。',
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
      if (confirmed != true) return;
      await _api.deleteConversions(
        _selected.toList(),
        previewId: preview['preview_id'].toString(),
      );
      _selected.clear();
      _message('已加入队列：删除转换文件');
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _editItem(Map<String, dynamic> item) async {
    final id = item['id']?.toString() ?? '';
    if (id.isEmpty) return;
    await showDialog<bool>(
      context: context,
      builder: (_) => TrackMetadataDialog(
        api: _api,
        title: item['title']?.toString() ?? item['name']?.toString() ?? '',
        artist: item['artist']?.toString() ?? '',
        album: item['album']?.toString() ?? '',
        releaseDate: item['release_date']?.toString() ?? '',
        lyrics: item['lyrics']?.toString() ?? '',
        onSave: (title, artist, album, releaseDate, lyrics, coverPath) async {
          await _api.editConversionItem(
            id: id,
            title: title,
            artist: artist,
            album: album,
            releaseDate: releaseDate,
            lyrics: lyrics,
            coverPath: coverPath,
          );
          await _load();
          _message('转换文件信息已保存');
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) => DropTarget(
    onDragDone: _ffmpegAvailable
        ? (detail) => unawaited(
            _convert(detail.files.map((file) => file.path).toList()),
          )
        : null,
    child: ListView(
      padding: const EdgeInsets.all(18),
      children: [
        SectionTitle(
          title: '格式转换',
          subtitle: '音频或视频转 MP3 / WAV，产物保存在应用数据目录',
          action: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                onPressed: _loading ? null : _load,
                icon: const Icon(Icons.refresh),
                tooltip: '重新读取',
              ),
              const SizedBox(width: 6),
              FilledButton.icon(
                onPressed: _ffmpegAvailable ? () => _convert() : null,
                icon: const Icon(Icons.add),
                label: const Text('添加文件'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 14,
          runSpacing: 10,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'mp3', label: Text('MP3')),
                ButtonSegment(value: 'wav', label: Text('WAV')),
              ],
              selected: {_target},
              onSelectionChanged: (value) =>
                  setState(() => _target = value.first),
            ),
            Checkbox(
              value: _syncAfter,
              onChanged: (value) => setState(() => _syncAfter = value ?? false),
            ),
            const Text('转换后同步 iPod'),
          ],
        ),
        const SizedBox(height: 10),
        if (!_ffmpegAvailable)
          Notice(
            icon: Icons.error_outline,
            title: 'FFmpeg 不可用',
            text: _ffmpegDetail,
          ),
        const Notice(
          icon: Icons.lock_outline,
          text:
              '加密格式：NCM、MGG、MFLAC、KGG、KGM、KGMA。'
              '支持解包本地文件；部分 MGG、MFLAC、KGG 文件需要原下载设备或账号保存的本地密钥。',
        ),
        const Notice(
          icon: Icons.info_outline,
          title: '支持的常用格式',
          text:
              '音频：MP3、M4A、AAC、FLAC、WAV、AIFF、OGG、OPUS、APE、WMA。\n'
              '视频：MP4、M4V、MOV、AVI、MKV、WEBM、MPEG、MPG、3GP。\n'
              '导出格式：MP3 或 WAV。',
        ),
        if (_directory.isNotEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(
              '保存位置：$_directory',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        if (_selected.isNotEmpty)
          Align(
            alignment: Alignment.centerRight,
            child: Wrap(
              spacing: 8,
              children: [
                FilledButton.icon(
                  onPressed: _sync,
                  icon: const Icon(Icons.sync),
                  label: Text('同步 ${_selected.length} 个'),
                ),
                OutlinedButton.icon(
                  onPressed: _delete,
                  icon: const Icon(Icons.delete_outline),
                  label: const Text('删除'),
                ),
              ],
            ),
          ),
        if (_items.isEmpty && !_loading)
          const Notice(
            icon: Icons.audio_file_outlined,
            title: '还没有转换文件',
            text: '可以拖入音频或视频，也可以点击右上角添加。',
          )
        else
          ..._items.map((item) {
            final id = item['id'].toString();
            final path = item['path']?.toString() ?? '';
            return ListTile(
              leading: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Consumer<MediaPlaybackController?>(
                    builder: (context, media, _) => IconButton(
                      icon: Icon(
                        media?.path == path && media?.playing == true
                            ? Icons.pause
                            : Icons.play_arrow,
                      ),
                      tooltip: media?.path == path && media?.playing == true
                          ? '暂停播放'
                          : '播放歌曲',
                      visualDensity: VisualDensity.compact,
                      onPressed: media == null || path.isEmpty
                          ? null
                          : () => media.toggle(path),
                    ),
                  ),
                  Checkbox(
                    value: _selected.contains(id),
                    onChanged: (_) => setState(() {
                      _selected.contains(id)
                          ? _selected.remove(id)
                          : _selected.add(id);
                    }),
                  ),
                ],
              ),
              title: Text(item['name'].toString()),
              subtitle: Text('${item['format']} · ${item['size_text']}'),
              trailing: IconButton(
                icon: const Icon(Icons.edit_outlined, size: 18),
                tooltip: '编辑歌曲',
                visualDensity: VisualDensity.compact,
                onPressed: () => _editItem(item),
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
