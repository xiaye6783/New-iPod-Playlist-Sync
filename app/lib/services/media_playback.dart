import 'package:flutter/services.dart';

import 'package:flutter/foundation.dart';

class MediaPlaybackController extends ChangeNotifier {
  static const _channel = MethodChannel('com.ipodplaylistsync/media');

  String _path = '';
  bool _playing = false;
  int _request = 0;

  String get path => _path;
  bool get playing => _playing;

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
    _playing = true;
    notifyListeners();
    return _channel
        .invokeMethod<void>('play', {'path': path, 'request': request})
        .catchError((error) {
          if (request == _request) {
            _path = '';
            _playing = false;
            notifyListeners();
          }
        });
  }

  Future<void> open(String path) {
    if (path.isEmpty) return Future<void>.value();
    final request = ++_request;
    _path = '';
    _playing = false;
    notifyListeners();
    return _channel.invokeMethod<void>('open', {
      'path': path,
      'request': request,
    });
  }

  Future<void> stop() {
    ++_request;
    _path = '';
    _playing = false;
    notifyListeners();
    return _channel.invokeMethod<void>('stop');
  }
}
