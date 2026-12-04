import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:ipod_manager/api/client.dart';
import 'package:ipod_manager/widgets/qr_login_dialog.dart';

http.Response _json(Map<String, dynamic> body) => http.Response(
  jsonEncode(body),
  200,
  headers: <String, String>{'content-type': 'application/json'},
);

Map<String, dynamic> _loginState(String state, {required bool finished}) =>
    <String, dynamic>{
      'session_id': 'test-session',
      'state': state,
      'message': state == 'expired' ? '二维码已过期' : '等待扫码',
      'finished': finished,
      'request_count': 1,
      'account': null,
      'image_base64': '',
    };

Future<void> _open(
  WidgetTester tester,
  ApiClient api, {
  MusicPlatform platform = MusicPlatform.netease,
}) async {
  await tester.pumpWidget(
    MaterialApp(
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () => showLoginDialog(context, api, platform: platform),
          child: const Text('登录'),
        ),
      ),
    ),
  );
  await tester.tap(find.text('登录'));
  await tester.pump();
}

void main() {
  testWidgets('二维码过期后换一张再关闭会取消新登录作业', (tester) async {
    var starts = 0;
    var cancels = 0;
    final api = ApiClient(
      baseUrl: 'http://test',
      httpClient: MockClient((request) async {
        if (request.url.path == '/api/account/login' &&
            request.method == 'POST') {
          starts += 1;
          return _json(
            _loginState(
              starts == 1 ? 'expired' : 'waiting',
              finished: starts == 1,
            ),
          );
        }
        if (request.url.path == '/api/account/login/cancel') {
          cancels += 1;
          return _json(<String, dynamic>{'ok': true});
        }
        return _json(_loginState('waiting', finished: false));
      }),
    );
    addTearDown(api.dispose);

    await _open(tester, api);
    await tester.pump();
    expect(find.text('换一张'), findsOneWidget);

    await tester.tap(find.text('换一张'));
    await tester.pump();
    expect(starts, 2);

    await tester.tap(find.text('取消'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(cancels, greaterThanOrEqualTo(2));
  });

  testWidgets('QQ 音乐弹窗关闭时调用 QQ 登录取消接口', (tester) async {
    final calls = <String>[];
    final api = ApiClient(
      baseUrl: 'http://test',
      httpClient: MockClient((request) async {
        calls.add('${request.method} ${request.url.path}');
        if (request.url.path == '/api/qqmusic/account/login') {
          return _json(_loginState('waiting', finished: false));
        }
        return _json(<String, dynamic>{'ok': true});
      }),
    );
    addTearDown(api.dispose);

    await _open(tester, api, platform: MusicPlatform.qqmusic);
    await tester.pump();
    await tester.tap(find.text('取消'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(calls, contains('POST /api/qqmusic/account/login'));
    expect(calls, contains('POST /api/qqmusic/account/login/cancel'));
  });
}
