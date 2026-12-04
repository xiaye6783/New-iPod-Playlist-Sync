import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:ipod_manager/services/media_playback.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('com.ipodplaylistsync/media');
  late Directory temporaryDirectory;
  late List<MethodCall> nativeCalls;
  late List<Uri> requests;

  setUp(() async {
    temporaryDirectory = await Directory.systemTemp.createTemp(
      'ipod-playback-test-',
    );
    nativeCalls = <MethodCall>[];
    requests = <Uri>[];
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          nativeCalls.add(call);
          return null;
        });
  });

  tearDown(() async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
    if (await temporaryDirectory.exists()) {
      await temporaryDirectory.delete(recursive: true);
    }
  });

  MediaPlaybackController controller() => MediaPlaybackController(
    temporaryDirectory: () async => temporaryDirectory,
    httpClientFactory: () => MockClient((request) async {
      requests.add(request.url);
      return http.Response.bytes(<int>[1, 2, 3, 4], 200);
    }),
  );

  test('online media is cached locally before native playback', () async {
    final media = controller();
    addTearDown(media.dispose);

    await media.toggleUrl('netease:100:1', 'https://media.test/song.mp3');

    expect(requests, <Uri>[Uri.parse('https://media.test/song.mp3')]);
    expect(media.playing, isTrue);
    expect(media.loading, isFalse);
    expect(await File(media.path).readAsBytes(), <int>[1, 2, 3, 4]);
    expect(nativeCalls.single.method, 'play');
  });

  test(
    'same online source pauses and resumes without another download',
    () async {
      final media = controller();
      addTearDown(media.dispose);
      const source = 'qqmusic:100:2';

      await media.toggleUrl(source, 'https://media.test/song.m4a');
      await media.toggleCurrent(source);
      await media.toggleCurrent(source);

      expect(requests, hasLength(1));
      expect(nativeCalls.map((call) => call.method), <String>[
        'play',
        'pause',
        'resume',
      ]);
      expect(media.playing, isTrue);
    },
  );

  test('switching online sources downloads and plays the new source', () async {
    final media = controller();
    addTearDown(media.dispose);

    await media.toggleUrl('netease:100:1', 'https://media.test/one.mp3');
    await media.toggleUrl('netease:100:2', 'https://media.test/two.mp3');

    expect(requests, hasLength(2));
    expect(media.source, 'netease:100:2');
    expect(nativeCalls.map((call) => call.method), <String>['play', 'play']);
  });
}
