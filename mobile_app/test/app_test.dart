// MOCK data only: a fake backend and a fake phone. Contacts here are not real.
import 'dart:convert';

import 'package:civic_signal/api.dart';
import 'package:civic_signal/device.dart';
import 'package:civic_signal/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class FakeDevice implements Device {
  final opened = <String>[];
  String? locationProblem;
  int fileSize = 10;

  @override
  Future<Place> location() async {
    if (locationProblem != null) throw DeviceException(locationProblem!);
    return (latitude: 12.9, longitude: 77.6);
  }

  @override
  Future<bool> open(String link) async {
    opened.add(link);
    return true;
  }

  @override
  Future<String?> photo({required bool camera}) async => 'photo.jpg';
  @override
  Future<String?> video() async => null;
  @override
  Future<void> startVoice() async {}
  @override
  Future<String?> stopVoice() async => 'voice.wav';
  @override
  Future<int> size(String path) async => fileSize;
  @override
  void dispose() {}
}

Map<String, dynamic> report(String status, [Map<String, dynamic> more = const {}]) =>
    {'id': 'r1', 'status': status, ...more};

Map<String, dynamic> draft(int version, {String body = 'Mock body'}) => {
      'authority': {
        'authority_name': 'Mock authority',
        'reason': 'Mock reason',
        'contacts': [
          {
            'channel': 'EMAIL',
            'value': 'mock@mock.gov.in',
            'source_url': 'https://mock.gov.in/',
            'checked_at': '2026-12-25T00:00:00Z',
          },
        ],
      },
      'draft': {
        'subject': 'Mock subject',
        'body': body,
        'version': version,
        'written_by': 'AI',
      },
    };

/// Answers each "METHOD step" with the next scripted reply and records the calls.
class FakeBackend {
  FakeBackend(this.replies);
  final Map<String, List<Object>> replies;
  final calls = <String>[];
  final bodies = <String, Object?>{};

  Api get api => Api('http://mock', client: MockClient((request) async {
        final call = '${request.method} ${request.url.pathSegments.last}';
        calls.add(call);
        if (request.headers['content-type']?.startsWith('application/json') ?? false) {
          bodies[call] = jsonDecode(request.body);
        }
        final reply = replies[call]!.removeAt(0);
        if (reply is Exception) throw reply;
        final (status, json) = reply is (int, Object) ? reply : (200, reply);
        return http.Response.bytes(utf8.encode(jsonEncode(json)), status);
      }));
}

Future<FakeDevice> start(
  WidgetTester tester,
  FakeBackend backend, {
  String text = 'Streetlight is off',
  FakeDevice? device,
}) async {
  tester.view.physicalSize = const Size(1080, 3600);
  addTearDown(tester.view.reset);
  final phone = device ?? FakeDevice();
  await tester.pumpWidget(CivicSignalApp(api: backend.api, device: phone));
  if (text.isNotEmpty) await tester.enterText(find.byType(TextField), text);
  await tester.tap(find.text('Continue'));
  await tester.pumpAndSettle();
  return phone;
}

void main() {
  testWidgets('goes from report to approved handover, and never opens an app early',
      (tester) async {
    final backend = FakeBackend({
      'POST reports': [report('SUBMITTED')],
      'POST analyse': [report('ANALYSED')],
      'POST authority': [report('AUTHORITY_FOUND', draft(1)..remove('draft'))],
      'POST draft': [report('DRAFTED', draft(1))],
      'PUT draft': [report('DRAFTED', draft(2, body: 'My words'))],
      'POST approve': [report('APPROVED', draft(2, body: 'My words'))],
      'POST handover': [
        {
          'channel': 'EMAIL',
          'official_contact': 'mock@mock.gov.in',
          'link': 'mailto:demo@example.com',
          'subject': 'Mock subject',
          'body': 'My words',
          'note': 'DEMO: mock note',
        },
      ],
    });
    final device = await start(tester, backend);
    expect(find.text('In danger? Call 112 now.'), findsOneWidget);
    expect(find.textContaining('mock@mock.gov.in'), findsNothing);

    await tester.enterText(find.widgetWithText(TextField, 'Mock body'), 'My words');
    await tester.tap(find.text('I have read it. Approve this text'));
    await tester.pumpAndSettle();
    expect(
        backend.bodies['PUT draft'], {'subject': 'Mock subject', 'body': 'My words', 'version': 1});
    expect(backend.bodies['POST approve'], {'version': 2});

    await tester.tap(find.textContaining('mock@mock.gov.in'));
    await tester.pumpAndSettle();
    expect(find.text('DEMO: mock note'), findsOneWidget);
    expect(device.opened, isEmpty);
    await tester.tap(find.text('Open'));
    expect(device.opened, ['mailto:demo@example.com']);
  });

  testWidgets('unchanged text is approved without an extra edit', (tester) async {
    final backend = FakeBackend({
      'POST reports': [report('DRAFTED', draft(1))],
      'POST approve': [report('APPROVED', draft(1))],
    });
    await start(tester, backend);
    await tester.tap(find.text('I have read it. Approve this text'));
    await tester.pumpAndSettle();
    expect(backend.calls, ['POST reports', 'POST approve']);
  });

  testWidgets('an emergency stops everything until the citizen says otherwise', (tester) async {
    final backend = FakeBackend({
      'POST reports': [
        report('EMERGENCY', {
          'emergency': {'message': 'Call 112 now, mock.'},
        }),
      ],
      'POST not-emergency': [report('NEEDS_CLARIFICATION')],
    });
    final device = await start(tester, backend);
    expect(find.text('Call 112 now, mock.'), findsOneWidget);
    expect(backend.calls, ['POST reports']);
    await tester.tap(find.text('Open dialler'));
    expect(device.opened, ['tel:112']);
    await tester.tap(find.text('This is not an emergency'));
    await tester.pumpAndSettle();
    expect(find.text('Send answer'), findsOneWidget);
  });

  testWidgets('a failed step shows the message once and can be retried', (tester) async {
    final failed = report('ANALYSED', {'message': 'Your report is saved.'});
    final backend = FakeBackend({
      'POST reports': [report('SUBMITTED')],
      'POST analyse': [report('ANALYSED')],
      'POST authority': [failed, report('AUTHORITY_FOUND')],
      'POST draft': [report('DRAFTED', draft(1))],
    });
    await start(tester, backend);
    expect(find.text('Your report is saved.'), findsOneWidget);
    expect(backend.calls.where((call) => call == 'POST authority'), hasLength(1));
    await tester.tap(find.text('Try again'));
    await tester.pumpAndSettle();
    expect(find.text('Check your complaint'), findsOneWidget);
  });

  testWidgets('no connection keeps what the citizen wrote', (tester) async {
    final backend = FakeBackend({
      'POST reports': [http.ClientException('mock')],
    });
    await start(tester, backend);
    expect(find.textContaining('Cannot reach CivicSignal'), findsOneWidget);
    expect(find.text('Streetlight is off'), findsOneWidget);
  });

  testWidgets('nothing is sent without content or location', (tester) async {
    final backend = FakeBackend({});
    await start(tester, backend, text: '');
    expect(find.textContaining('Add a description'), findsOneWidget);
    await start(tester, backend, device: FakeDevice()..locationProblem = 'Turn on location');
    expect(find.text('Turn on location'), findsOneWidget);
    expect(backend.calls, isEmpty);
  });

  testWidgets('files that are too large are refused before uploading', (tester) async {
    final device = FakeDevice()..fileSize = 20 * 1024 * 1024;
    await tester.pumpWidget(CivicSignalApp(api: FakeBackend({}).api, device: device));
    await tester.tap(find.text('Gallery'));
    await tester.pumpAndSettle();
    expect(find.textContaining('too large'), findsOneWidget);
    expect(find.byType(InputChip), findsNothing);
  });
}
