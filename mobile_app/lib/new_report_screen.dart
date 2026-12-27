import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'device.dart';
import 'report_controller.dart';
import 'report_screen.dart';
import 'widgets.dart';

typedef _Attached = ({String label, IconData icon, String path});

class NewReportScreen extends StatefulWidget {
  const NewReportScreen({super.key, required this.api, required this.device});
  final Api api;
  final Device device;

  @override
  State<NewReportScreen> createState() => _NewReportScreenState();
}

class _NewReportScreenState extends State<NewReportScreen> {
  // The same limits as the backend, so the citizen finds out before uploading.
  static const _maxFiles = 4;
  static const _maxBytes = 14 * 1024 * 1024;
  static const _maxVoice = Duration(minutes: 2);

  final _text = TextEditingController();
  final _files = <_Attached>[];
  Timer? _voiceLimit;
  bool _recording = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _voiceLimit?.cancel();
    _text.dispose();
    super.dispose();
  }

  Future<void> _try(Future<void> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } on DeviceException catch (error) {
      _error = error.message;
    } on ApiException catch (error) {
      _error = error.message;
    } on Exception {
      _error = 'That did not work. Please try again.';
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _attach(String label, IconData icon, Future<String?> Function() pick) =>
      _try(() async {
        final path = await pick();
        if (path == null) return;
        var total = await widget.device.size(path);
        for (final file in _files) {
          total += await widget.device.size(file.path);
        }
        if (total > _maxBytes) {
          throw DeviceException('The files are too large. Try a shorter video or fewer files.');
        }
        _files.add((label: label, icon: icon, path: path));
      });

  Future<void> _toggleVoice() async {
    if (_recording) {
      _voiceLimit?.cancel();
      _recording = false;
      return _attach('Voice note', Icons.mic, widget.device.stopVoice);
    }
    await _try(() async {
      await widget.device.startVoice();
      _recording = true;
      _voiceLimit = Timer(_maxVoice, () {
        if (mounted && _recording) _toggleVoice();
      });
    });
  }

  Future<void> _submit() => _try(() async {
        FocusScope.of(context).unfocus(); // Otherwise the keyboard returns on Back.
        final description = _text.text.trim();
        if (description.isEmpty && _files.isEmpty) {
          throw DeviceException('Add a description, photo, video or voice note.');
        }
        final place = await widget.device.location();
        final report = await widget.api.submit(
          description: description,
          latitude: place.latitude,
          longitude: place.longitude,
          files: [for (final file in _files) file.path],
        );
        if (!mounted) return;
        _text.clear();
        _files.clear();
        unawaited(Navigator.of(context).push(MaterialPageRoute<void>(
          builder: (_) => ReportScreen(
            controller: ReportController(widget.api, report),
            device: widget.device,
          ),
        )));
      });

  @override
  Widget build(BuildContext context) {
    final canAttach = !_busy && !_recording && _files.length < _maxFiles;
    final device = widget.device;
    return Scaffold(
      appBar: AppBar(title: const Text('Report a civic issue')),
      body: SafeArea(
        child: Column(children: [
          SafetyBanner(device: device),
          Expanded(
            child: ListView(padding: const EdgeInsets.all(16), children: [
              TextField(
                controller: _text,
                enabled: !_busy,
                minLines: 4,
                maxLines: 10,
                maxLength: 5000,
                decoration: const InputDecoration(
                  labelText: 'What is the problem?',
                  helperText: 'Any language. Or just add a photo, video or voice note.',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              Wrap(spacing: 8, runSpacing: 4, children: [
                OutlinedButton.icon(
                  onPressed: canAttach
                      ? () => _attach('Photo', Icons.photo, () => device.photo(camera: true))
                      : null,
                  icon: const Icon(Icons.photo_camera),
                  label: const Text('Take photo'),
                ),
                OutlinedButton.icon(
                  onPressed: canAttach
                      ? () => _attach('Photo', Icons.photo, () => device.photo(camera: false))
                      : null,
                  icon: const Icon(Icons.photo_library),
                  label: const Text('Gallery'),
                ),
                OutlinedButton.icon(
                  onPressed:
                      canAttach ? () => _attach('Video', Icons.videocam, device.video) : null,
                  icon: const Icon(Icons.videocam),
                  label: const Text('Video (15 s)'),
                ),
                OutlinedButton.icon(
                  onPressed: _recording || canAttach ? _toggleVoice : null,
                  icon: Icon(_recording ? Icons.stop : Icons.mic),
                  label: Text(_recording ? 'Stop recording' : 'Voice note'),
                ),
              ]),
              Wrap(spacing: 8, children: [
                for (final file in _files)
                  InputChip(
                    avatar: Icon(file.icon, size: 18),
                    label: Text(file.label),
                    onDeleted: _busy ? null : () => setState(() => _files.remove(file)),
                  ),
              ]),
              const SizedBox(height: 8),
              const Text(
                'We use your current location, so report from where the problem is. Your report '
                'is processed by Google Gemini. Please avoid faces and number plates.',
              ),
              if (_error != null) Notice(_error!, isError: true),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: _busy || _recording ? null : _submit,
                child: Text(_busy ? 'Please wait...' : 'Continue'),
              ),
              const SizedBox(height: 16),
              Text(
                'CivicSignal is not a government app and never sends a complaint for you.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ]),
          ),
        ]),
      ),
    );
  }
}
