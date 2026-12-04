import 'dart:async';
import 'dart:io';

import 'package:desktop_drop/desktop_drop.dart';
import 'package:flutter/material.dart';

import '../l10n/app_localizations.dart';

import '../api/client.dart';
import '../services/file_picker.dart';
import 'common.dart';

class TrackMetadataDialog extends StatefulWidget {
  const TrackMetadataDialog({
    super.key,
    required this.api,
    required this.title,
    required this.artist,
    required this.album,
    required this.releaseDate,
    required this.lyrics,
    required this.onSave,
    this.artworkUrl,
    this.ipodSave = true,
  });

  final ApiClient api;
  final String title;
  final String artist;
  final String album;
  final String releaseDate;
  final String lyrics;
  final String? artworkUrl;
  final bool ipodSave;
  final Future<void> Function(
    String title,
    String artist,
    String album,
    String releaseDate,
    String lyrics,
    String coverPath,
  )
  onSave;

  @override
  State<TrackMetadataDialog> createState() => _TrackMetadataDialogState();
}

class _TrackMetadataDialogState extends State<TrackMetadataDialog> {
  late final _title = TextEditingController(text: widget.title);
  late final _artist = TextEditingController(text: widget.artist);
  late final _album = TextEditingController(text: widget.album);
  late final _date = TextEditingController(text: widget.releaseDate);
  late final _lyrics = TextEditingController(text: widget.lyrics);
  final _picker = FilePickerService();
  String _cover = '';
  bool _saving = false;

  @override
  void dispose() {
    for (final controller in [_title, _artist, _album, _date, _lyrics]) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> _readLrc(String path) async {
    try {
      final result = await widget.api.readLyrics(path);
      if (mounted) {
        _lyrics.text = result['lyrics']?.toString() ?? '';
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: AppText(error.toString())));
      }
    }
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      await widget.onSave(
        _title.text,
        _artist.text,
        _album.text,
        _date.text,
        _lyrics.text,
        _cover,
      );
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: AppText(error.toString())));
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const AppText('编辑歌曲'),
    content: SizedBox(
      width: 600,
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                SizedBox(
                  width: 92,
                  height: 92,
                  child: _cover.isNotEmpty
                      ? Image.file(File(_cover), fit: BoxFit.cover)
                      : (widget.artworkUrl == null
                            ? const Icon(Icons.album, size: 52)
                            : Image.network(
                                widget.artworkUrl!,
                                fit: BoxFit.cover,
                                errorBuilder: (_, error, stack) =>
                                    const Icon(Icons.album, size: 52),
                              )),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () async {
                      final paths = await _picker.pickImageFiles();
                      if (paths.isNotEmpty) {
                        setState(() => _cover = paths.first);
                      }
                    },
                    icon: const Icon(Icons.image_outlined),
                    label: AppText(_cover.isEmpty ? '更换封面' : '已选择新封面'),
                  ),
                ),
              ],
            ),
            TextField(
              controller: _title,
              decoration: InputDecoration(labelText: context.ui('歌名')),
            ),
            TextField(
              controller: _artist,
              decoration: InputDecoration(labelText: context.ui('艺人')),
            ),
            TextField(
              controller: _album,
              decoration: InputDecoration(labelText: context.ui('专辑')),
            ),
            TextField(
              controller: _date,
              decoration: InputDecoration(
                labelText: context.ui('发行日期（YYYY-MM-DD）'),
              ),
            ),
            const SizedBox(height: 8),
            DropTarget(
              onDragDone: (detail) {
                final path = detail.files
                    .map((file) => file.path)
                    .firstWhere(
                      (path) => path.toLowerCase().endsWith('.lrc'),
                      orElse: () => '',
                    );
                if (path.isNotEmpty) unawaited(_readLrc(path));
              },
              child: TextField(
                controller: _lyrics,
                minLines: 6,
                maxLines: 12,
                decoration: InputDecoration(
                  labelText: context.ui('歌词（可拖入 .lrc 文件）'),
                  alignLabelWithHint: true,
                  border: OutlineInputBorder(),
                ),
              ),
            ),
            const SizedBox(height: 10),
            NoticeText(
              text: widget.ipodSave
                  ? '保存会更新歌曲文件标签和 iPod 音乐数据库。'
                  : '保存会更新应用中的转换文件标签。',
            ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: _saving ? null : () => Navigator.pop(context),
        child: const AppText('取消'),
      ),
      FilledButton(
        onPressed: _saving ? null : _save,
        child: AppText(_saving ? '保存中…' : '保存'),
      ),
    ],
  );
}

class NoticeText extends StatelessWidget {
  const NoticeText({required this.text, super.key});
  final String text;
  @override
  Widget build(BuildContext context) =>
      AppText(text, style: Theme.of(context).textTheme.bodySmall);
}
