import 'package:flutter/material.dart';

import 'device.dart';

/// Always visible, whatever the AI decides.
class SafetyBanner extends StatelessWidget {
  const SafetyBanner({super.key, required this.device});
  final Device device;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Material(
      color: colors.errorContainer,
      child: ListTile(
        dense: true,
        leading: Icon(Icons.emergency, color: colors.onErrorContainer),
        title: Text(
          'In danger? Call 112 now.',
          style: TextStyle(color: colors.onErrorContainer, fontWeight: FontWeight.bold),
        ),
        trailing: TextButton(
          onPressed: () => device.open('tel:112'),
          child: const Text('Open dialler'),
        ),
      ),
    );
  }
}

class Notice extends StatelessWidget {
  const Notice(this.text, {super.key, this.isError = false});
  final String text;
  final bool isError;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Semantics(
      liveRegion: true,
      child: Card(
        color: isError ? colors.errorContainer : colors.secondaryContainer,
        child: Padding(padding: const EdgeInsets.all(12), child: Text(text)),
      ),
    );
  }
}
