import 'dart:io';

import 'package:geolocator/geolocator.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';
import 'package:url_launcher/url_launcher.dart';

class DeviceException implements Exception {
  DeviceException(this.message);
  final String message;
}

typedef Place = ({double latitude, double longitude});

/// Everything the app asks the phone to do. Tests replace this with a fake.
class Device {
  final _picker = ImagePicker();
  final _recorder = AudioRecorder();

  Future<Place> location() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw DeviceException('Turn on location so we can say where the problem is.');
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
      throw DeviceException('Allow location for CivicSignal in your phone settings.');
    }
    try {
      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(timeLimit: Duration(seconds: 20)),
      );
      return (latitude: position.latitude, longitude: position.longitude);
    } on Exception {
      throw DeviceException('Could not find your location. Please try again.');
    }
  }

  // Resizing saves mobile data and turns HEIC photos into JPEG, which the backend accepts.
  Future<String?> photo({required bool camera}) async => (await _picker.pickImage(
        source: camera ? ImageSource.camera : ImageSource.gallery,
        maxWidth: 1600,
        maxHeight: 1600,
        imageQuality: 85,
      ))
          ?.path;

  Future<String?> video() async => (await _picker.pickVideo(
        source: ImageSource.camera,
        maxDuration: const Duration(seconds: 15),
      ))
          ?.path;

  Future<void> startVoice() async {
    if (!await _recorder.hasPermission()) {
      throw DeviceException('Allow the microphone to record a voice note.');
    }
    final folder = await getTemporaryDirectory();
    final name = 'voice_${DateTime.now().millisecondsSinceEpoch}.wav';
    await _recorder.start(
      const RecordConfig(encoder: AudioEncoder.wav, sampleRate: 16000, numChannels: 1),
      path: '${folder.path}/$name',
    );
  }

  Future<String?> stopVoice() => _recorder.stop();

  Future<int> size(String path) => File(path).length();

  Future<bool> open(String link) async {
    try {
      return await launchUrl(Uri.parse(link), mode: LaunchMode.externalApplication);
    } on Exception {
      return false; // No app on this phone can open it.
    }
  }

  void dispose() => _recorder.dispose();
}
