import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

class MediaPlaybackController extends ChangeNotifier {
  MediaPlaybackController({
    http.Client Function()? httpClientFactory,
    Future<Directory> Function()? temporaryDirectory,
  }) : _httpClientFactory = httpClientFactory ?? http.Client.new,
       _temporaryDirectory = temporaryDirectory ?? getTemporaryDirectory;

  static const _channel = MethodChannel('com.ipodplaylistsync/media');

  final http.Client Function() _httpClientFactory;
  final Future<Directory> Function() _temporaryDirectory;

  String _path = '';
  String _source = '';
  bool _playing = false;
  bool _loading = false;
  int _request = 0;

  String get path => _path;
  bool get playing => _playing;
  bool get loading => _loading;
  String get source => _source;

  bool isCurrent(String source) => _source == source;

  Future<void> toggleCurrent(String source) {
    if (_source != source || _path.isEmpty) return Future<void>.value();
    _playing = !_playing;
    notifyListeners();
    return _channel.invokeMethod<void>(_playing ? 'resume' : 'pause');
  }

  Future<void> toggle(String path) {
    if (path.isEmpty) return Future<void>.value();
    final request = ++_request;
    if (_path == path && _playing) {
      _playing = false;
      notifyListeners();
      return _channel.invokeMethod<void>('pause');
    }
    if (_path == path) {
      _playing = true;
      notifyListeners();
      return _channel.invokeMethod<void>('resume');
    }

    // Do not queue a second mechanical-disk read behind the first one. The
    // native side copies to a local cache and ignores stale requests.
    _path = path;
    _source = path;
    _playing = true;
    notifyListeners();
    return _channel
        .invokeMethod<void>('play', {'path': path, 'request': request})
        .catchError((error) {
          if (request == _request) {
            _path = '';
            _source = '';
            _playing = false;
            notifyListeners();
          }
        });
  }

  Future<void> toggleUrl(String source, String url) async {
    if (source.isEmpty || url.isEmpty) return;
    if (_source == source && _path.isNotEmpty) {
      return toggleCurrent(source);
    }

    final request = ++_request;
    _source = source;
    _path = '';
    _playing = false;
    _loading = true;
    notifyListeners();
    try {
      final file = await _cacheOnlineMedia(source, url);
      if (request != _request) return;
      _path = file.path;
      _playing = true;
      _loading = false;
      notifyListeners();
      await _channel.invokeMethod<void>('play', {
        'path': file.path,
        'request': request,
      });
    } catch (_) {
      if (request == _request) {
        _source = '';
        _path = '';
        _playing = false;
        _loading = false;
        notifyListeners();
      }
      rethrow;
    }
  }

  Future<File> _cacheOnlineMedia(String source, String url) async {
    final directory = Directory(
      p.join(
        (await _temporaryDirectory()).path,
        'ipod-playlist-sync',
        'online',
      ),
    );
    await directory.create(recursive: true);
    final safeName = source.replaceAll(RegExp(r'[^A-Za-z0-9_.-]'), '_');
    final uri = Uri.parse(url);
    final extension = p.extension(uri.path).isEmpty
        ? '.mp3'
        : p.extension(uri.path);
    final target = File(p.join(directory.path, '$safeName$extension'));
    if (await target.exists() && await target.length() > 0) return target;

    final partial = File('${target.path}.part');
    final client = _httpClientFactory();
    IOSink? sink;
    try {
      final request = http.Request('GET', uri);
      final response = await client
          .send(request)
          .timeout(const Duration(minutes: 3));
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw StateError('HTTP ${response.statusCode}');
      }
      if (await partial.exists()) await partial.delete();
      sink = partial.openWrite();
      await response.stream.timeout(const Duration(minutes: 3)).pipe(sink);
      sink = null;
      if (await target.exists()) await target.delete();
      return await partial.rename(target.path);
    } catch (_) {
      await sink?.close();
      if (await partial.exists()) await partial.delete();
      rethrow;
    } finally {
      client.close();
    }
  }

  Future<void> open(String path) {
    if (path.isEmpty) return Future<void>.value();
    final request = ++_request;
    _path = '';
    _source = '';
    _playing = false;
    _loading = false;
    notifyListeners();
    return _channel.invokeMethod<void>('open', {
      'path': path,
      'request': request,
    });
  }

  Future<void> stop() {
    ++_request;
    _path = '';
    _source = '';
    _playing = false;
    _loading = false;
    notifyListeners();
    return _channel.invokeMethod<void>('stop');
  }
}
