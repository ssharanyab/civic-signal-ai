import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'models.dart';

class ApiException implements Exception {
  ApiException(this.message);
  final String message;
}

class Api {
  Api(this.baseUrl, {http.Client? client}) : _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  Future<Report> submit({
    required String description,
    required double latitude,
    required double longitude,
    List<String> files = const [],
  }) async {
    final request = http.MultipartRequest('POST', Uri.parse('$baseUrl/reports'))
      ..fields['description'] = description
      ..fields['latitude'] = '$latitude'
      ..fields['longitude'] = '$longitude';
    for (final path in files) {
      request.files.add(await http.MultipartFile.fromPath('files', path));
    }
    return Report.fromJson(await _read(request));
  }

  /// [step] is analyse, authority, draft or not-emergency.
  Future<Report> run(String id, String step) => _report('POST', id, step);

  Future<Report> clarify(String id, String text) =>
      _report('POST', id, 'clarifications', {'text': text});

  Future<Report> edit(String id, String subject, String body, int version) =>
      _report('PUT', id, 'draft', {'subject': subject, 'body': body, 'version': version});

  Future<Report> approve(String id, int version) =>
      _report('POST', id, 'approve', {'version': version});

  Future<Handover> handOver(String id, int contact) async =>
      Handover.fromJson(await _read(_json('POST', id, 'handover', {'contact': contact})));

  Future<Report> _report(String method, String id, String step, [Object? body]) async =>
      Report.fromJson(await _read(_json(method, id, step, body)));

  http.Request _json(String method, String id, String step, [Object? body]) {
    final request = http.Request(method, Uri.parse('$baseUrl/reports/$id/$step'));
    if (body != null) {
      request.headers['content-type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    return request;
  }

  Future<Map<String, dynamic>> _read(http.BaseRequest request) async {
    final http.Response response;
    try {
      // The authority search may take two minutes, so wait a little longer than that.
      response = await http.Response.fromStream(
        await _client.send(request).timeout(const Duration(seconds: 150)),
      );
    } on TimeoutException {
      throw ApiException('This is taking too long. Please try again.');
    } on http.ClientException {
      throw ApiException('Cannot reach CivicSignal. Check your connection and try again.');
    }
    Object? json;
    try {
      json = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      json = null;
    }
    if (response.statusCode < 300 && json is Map<String, dynamic>) return json;
    final detail = json is Map ? json['detail'] : null;
    throw ApiException(detail is String ? detail : 'Something went wrong. Please try again.');
  }
}
