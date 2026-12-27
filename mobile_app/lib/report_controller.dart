import 'package:flutter/foundation.dart';

import 'api.dart';
import 'models.dart';

/// Moves one report through the backend's steps. The backend decides the status;
/// this class only asks for the next step and stops when the citizen is needed.
class ReportController extends ChangeNotifier {
  ReportController(this._api, this._report);

  static const _next = {
    'SUBMITTED': 'analyse',
    'ANALYSED': 'authority',
    'AUTHORITY_FOUND': 'draft',
  };
  static const _retry = {
    ..._next,
    'ANALYSIS_FAILED': 'analyse',
    'AUTHORITY_NOT_FOUND': 'authority',
  };

  final Api _api;
  Report _report;
  bool _busy = false;
  bool _disposed = false;
  String? _error;

  Report get report => _report;
  bool get busy => _busy;
  String? get error => _error;
  bool get canRetry => !_busy && _retry.containsKey(_report.status);

  Future<void> advance() => _guard(_runSteps);

  Future<void> retry() => _guard(() async {
        await _step(_retry[_report.status]!);
        await _runSteps();
      });

  Future<void> notEmergency() => _guard(() async {
        await _step('not-emergency');
        await _runSteps();
      });

  Future<void> clarify(String text) => _guard(() async {
        _set(await _api.clarify(_report.id, text));
        await _runSteps();
      });

  Future<void> newDraft() => _guard(() => _step('draft'));

  /// Approves exactly the text on the screen: any change is saved first.
  Future<void> approve(String subject, String body) => _guard(() async {
        final draft = _report.draft!;
        if (_report.status != 'DRAFTED' || subject != draft.subject || body != draft.body) {
          _set(await _api.edit(_report.id, subject, body, draft.version));
        }
        _set(await _api.approve(_report.id, _report.draft!.version));
      });

  Future<Handover?> handOver(int contact) async {
    Handover? result;
    await _guard(() async => result = await _api.handOver(_report.id, contact));
    return result;
  }

  Future<void> _runSteps() async {
    while (!_disposed) {
      final before = _report.status;
      final step = _next[before];
      if (step == null) return;
      await _step(step);
      // The same status means the step failed and the backend sent a message. Do not loop.
      if (_report.status == before) return;
    }
  }

  Future<void> _step(String name) async => _set(await _api.run(_report.id, name));

  void _set(Report report) {
    _report = report;
    _notify();
  }

  Future<void> _guard(Future<void> Function() action) async {
    if (_busy) return;
    _busy = true;
    _error = null;
    _notify();
    try {
      await action();
    } on ApiException catch (error) {
      _error = error.message;
    } finally {
      _busy = false;
      _notify();
    }
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
