import 'dart:async';

import 'package:desktop_drop/desktop_drop.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/client.dart';
import '../l10n/app_localizations.dart';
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

  void _message(String text) => ScaffoldMessenger.of(
    context,
  ).showSnackBar(SnackBar(content: AppText(text)));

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
    final l10n = context.l10n;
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
          title: AppText(l10n.text('confirmConversion')),
          content: AppText(
            l10n.text('conversionConfirmBody', {
                  'count': preview['count'] ?? 0,
                  'target': preview['target'] ?? _target.toUpperCase(),
                }) +
                (_syncAfter ? '\n${l10n.text('syncAfterConversionHint')}' : ''),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: AppText(l10n.text('cancel')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: AppText(l10n.text('startConversion')),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
      await _api.convertFiles(paths, target: _target, syncAfter: _syncAfter);
      if (!mounted) return;
      await context.read<AppState>().refreshNow();
      if (mounted) _message(l10n.text('queuedSeeProgress'));
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _sync() async {
    if (_selected.isEmpty) return;
    final l10n = context.l10n;
    try {
      await _api.syncConversions(_selected.toList());
      if (!mounted) return;
      await context.read<AppState>().refreshNow();
      if (mounted) _message(l10n.text('queuedSeeProgress'));
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _delete() async {
    if (_selected.isEmpty) return;
    final l10n = context.l10n;
    try {
      final preview = await _api.conversionDeletePreview(_selected.toList());
      if (!mounted) return;
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: AppText(l10n.text('confirmDeleteConverted')),
          content: AppText(
            l10n.text('deleteConvertedBody', {
              'count': preview['count'] ?? 0,
              'size': preview['size_text'] ?? '',
            }),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: AppText(l10n.text('cancel')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: AppText(l10n.text('confirmDelete')),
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
      if (mounted) _message(l10n.text('deleteConvertedQueued'));
    } catch (error) {
      _message(error.toString());
    }
  }

  Future<void> _editItem(Map<String, dynamic> item) async {
    final id = item['id']?.toString() ?? '';
    if (id.isEmpty) return;
    final l10n = context.l10n;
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
          if (mounted) _message(l10n.text('convertedMetadataSaved'));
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
          title: context.tr('conversion'),
          subtitle: context.tr('conversionSubtitle'),
          action: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                onPressed: _loading ? null : _load,
                icon: const Icon(Icons.refresh),
                tooltip: context.tr('refresh'),
              ),
              const SizedBox(width: 6),
              FilledButton.icon(
                onPressed: _ffmpegAvailable ? () => _convert() : null,
                icon: const Icon(Icons.add),
                label: AppText(context.tr('addFiles')),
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
                ButtonSegment(value: 'mp3', label: AppText('MP3')),
                ButtonSegment(value: 'wav', label: AppText('WAV')),
              ],
              selected: {_target},
              onSelectionChanged: (value) =>
                  setState(() => _target = value.first),
            ),
            Checkbox(
              value: _syncAfter,
              onChanged: (value) => setState(() => _syncAfter = value ?? false),
            ),
            AppText(context.tr('syncAfterConversion')),
          ],
        ),
        const SizedBox(height: 10),
        if (!_ffmpegAvailable)
          Notice(
            icon: Icons.error_outline,
            title: context.tr('ffmpegUnavailable'),
            text: _ffmpegDetail,
          ),
        Notice(
          icon: Icons.lock_outline,
          text: context.tr('encryptedFormatsHint'),
        ),
        Notice(
          icon: Icons.info_outline,
          title: context.tr('supportedFormats'),
          text: context.tr('supportedFormatsBody'),
        ),
        if (_directory.isNotEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: AppText(
              '${context.tr('saveLocation')}：$_directory',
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
                  label: AppText(
                    context.tr('syncItems', {'count': _selected.length}),
                  ),
                ),
                OutlinedButton.icon(
                  onPressed: _delete,
                  icon: const Icon(Icons.delete_outline),
                  label: AppText(context.tr('delete')),
                ),
              ],
            ),
          ),
        if (_items.isEmpty && !_loading)
          Notice(
            icon: Icons.audio_file_outlined,
            title: context.tr('noConvertedFiles'),
            text: context.tr('noConvertedFilesHint'),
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
                          ? context.tr('pause')
                          : context.tr('play'),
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
              title: AppText(item['name'].toString()),
              subtitle: AppText('${item['format']} · ${item['size_text']}'),
              trailing: IconButton(
                icon: const Icon(Icons.edit_outlined, size: 18),
                tooltip: context.tr('editTrack'),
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
