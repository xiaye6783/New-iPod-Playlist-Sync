import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:ipod_manager/api/client.dart';
import 'package:ipod_manager/widgets/qr_login_dialog.dart';

void main() {
  testWidgets('关闭取码中的弹窗也会取消后端登录作业', (tester) async {
    final start = Completer<http.Response>();
    final calls = <String>[];
    final api = ApiClient(
      baseUrl: 'http://test',
      httpClient: MockClient((request) async {
        calls.add('${request.method} ${request.url.path}');
        if (request.url.path == '/api/account/login' &&
            request.method == 'POST') {
          return start.future;
        }
        return http.Response(
          jsonEncode(<String, dynamic>{'ok': true}),
          200,
          headers: <String, String>{'content-type': 'application/json'},
        );
      }),
    );
    addTearDown(api.dispose);

    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () => showLoginDialog(context, api),
            child: const Text('登录'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('登录'));
    await tester.pump();

    await tester.tap(find.text('取消'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(calls, contains('POST /api/account/login/cancel'));

    start.complete(
      http.Response(
        jsonEncode(<String, dynamic>{
          'session_id': 'late',
          'state': 'waiting',
          'message': '等待扫码',
          'finished': false,
          'request_count': 1,
          'account': null,
          'image_base64': '',
        }),
        200,
        headers: <String, String>{'content-type': 'application/json'},
      ),
    );
    await tester.pump(const Duration(milliseconds: 50));

    expect(
      calls.where((call) => call == 'POST /api/account/login/cancel').length,
      greaterThanOrEqualTo(1),
    );
  });
}
