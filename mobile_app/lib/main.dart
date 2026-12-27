import 'package:flutter/material.dart';

import 'api.dart';
import 'device.dart';
import 'new_report_screen.dart';

/// 10.0.2.2 is how the Android emulator reaches your computer.
const apiUrl = String.fromEnvironment('API_URL', defaultValue: 'http://10.0.2.2:8000');

void main() => runApp(CivicSignalApp(api: Api(apiUrl), device: Device()));

class CivicSignalApp extends StatelessWidget {
  const CivicSignalApp({super.key, required this.api, required this.device});
  final Api api;
  final Device device;

  @override
  Widget build(BuildContext context) => MaterialApp(
        debugShowCheckedModeBanner: false,
        title: 'CivicSignal',
        theme: ThemeData(colorSchemeSeed: Colors.teal),
        darkTheme: ThemeData(colorSchemeSeed: Colors.teal, brightness: Brightness.dark),
        home: NewReportScreen(api: api, device: device),
      );
}
