import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'device.dart';
import 'models.dart';
import 'report_controller.dart';
import 'widgets.dart';

const _progress = {
  'SUBMITTED': 'Understanding the problem...',
  'ANALYSIS_FAILED': 'Understanding the problem...',
  'ANALYSED': 'Reading official websites to find who is responsible...',
  'AUTHORITY_NOT_FOUND': 'Reading official websites to find who is responsible...',
  'AUTHORITY_FOUND': 'Writing a draft for you to check...',
};

const _channels = {
  'PHONE': (icon: Icons.phone, label: 'Phone'),
  'EMAIL': (icon: Icons.email, label: 'Email'),
  'WHATSAPP': (icon: Icons.chat, label: 'WhatsApp'),
  'WEB_FORM': (icon: Icons.language, label: 'Official page'),
};

class ReportScreen extends StatefulWidget {
  const ReportScreen({super.key, required this.controller, required this.device});
  final ReportController controller;
  final Device device;

  @override
  State<ReportScreen> createState() => _ReportScreenState();
}

class _ReportScreenState extends State<ReportScreen> {
  final _answer = TextEditingController();
  final _subject = TextEditingController();
  final _body = TextEditingController();
  int? _shownVersion;
  bool _editing = false;

  ReportController get _controller => widget.controller;

  @override
  void initState() {
    super.initState();
    _controller
      ..addListener(_showNewDraft)
      ..advance();
  }

  @override
  void dispose() {
    _controller.dispose();
    _answer.dispose();
    _subject.dispose();
    _body.dispose();
    super.dispose();
  }

  void _showNewDraft() {
    final draft = _controller.report.draft;
    if (draft == null || draft.version == _shownVersion) return;
    _shownVersion = draft.version;
    _subject.text = draft.subject;
    _body.text = draft.body;
  }

  Future<void> _approve() async {
    await _controller.approve(_subject.text, _body.text);
    if (mounted && _controller.error == null) setState(() => _editing = false);
  }

  Future<void> _handOver(int index) async {
    final handover = await _controller.handOver(index);
    if (handover == null || !mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _HandoverSheet(handover: handover, device: widget.device),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Your report')),
        body: SafeArea(
          child: Column(children: [
            SafetyBanner(device: widget.device),
            Expanded(
              child: ListenableBuilder(
                listenable: _controller,
                builder: (context, _) => ListView(
                  padding: const EdgeInsets.all(16),
                  children: _content(context, _controller.report),
                ),
              ),
            ),
          ]),
        ),
      );

  List<Widget> _content(BuildContext context, Report report) {
    final titles = Theme.of(context).textTheme.titleMedium;
    final busy = _controller.busy;
    final approved = const {'APPROVED', 'HANDED_OVER'}.contains(report.status);
    return [
      if (report.emergencyMessage != null) Notice(report.emergencyMessage!, isError: true),
      if (report.summary != null) ...[
        Text('What we understood', style: titles),
        Text(report.summary!),
        const SizedBox(height: 16),
      ],
      if (report.authorityName != null) ...[
        Text('Who we think is responsible', style: titles),
        Text(report.authorityName!),
        Text(
          'Chosen by AI, so it can be wrong. ${report.authorityReason ?? ''}',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        const SizedBox(height: 16),
      ],
      if (busy) ...[
        const LinearProgressIndicator(),
        const SizedBox(height: 8),
        Text(_progress[report.status] ?? 'Please wait...'),
      ],
      if (!busy && report.message != null) Notice(report.message!),
      if (_controller.error != null) Notice(_controller.error!, isError: true),
      if (_controller.canRetry)
        FilledButton(onPressed: _controller.retry, child: const Text('Try again')),
      if (report.status == 'EMERGENCY')
        OutlinedButton(
          onPressed: busy ? null : _controller.notEmergency,
          child: const Text('This is not an emergency'),
        ),
      if (report.status == 'NEEDS_CLARIFICATION') ...[
        Text(report.question ?? 'Please tell us a little more.', style: titles),
        TextField(controller: _answer, enabled: !busy, maxLength: 2000, maxLines: null),
        FilledButton(
          onPressed: busy
              ? null
              : () {
                  if (_answer.text.trim().isNotEmpty) _controller.clarify(_answer.text.trim());
                },
          child: const Text('Send answer'),
        ),
      ],
      if (report.status == 'DRAFTED' || (approved && _editing))
        ..._draftEditor(report.draft!, busy, titles),
      if (approved && !_editing) ..._approvedView(report, busy, titles),
    ];
  }

  List<Widget> _draftEditor(Draft draft, bool busy, TextStyle? titles) => [
        Text('Check your complaint', style: titles),
        if (draft.writtenBy == 'TEMPLATE')
          const Notice('The AI could not write this one, so it is a simple template.'),
        const SizedBox(height: 8),
        TextField(
          controller: _subject,
          enabled: !busy,
          maxLength: 150,
          decoration: const InputDecoration(labelText: 'Subject', border: OutlineInputBorder()),
        ),
        TextField(
          controller: _body,
          enabled: !busy,
          maxLength: 5000,
          maxLines: null,
          decoration: const InputDecoration(labelText: 'Complaint', border: OutlineInputBorder()),
        ),
        FilledButton(
          onPressed: busy ? null : _approve,
          child: const Text('I have read it. Approve this text'),
        ),
        if (_controller.report.status == 'DRAFTED')
          TextButton(
            onPressed: busy ? null : _controller.newDraft,
            child: const Text('Write a new draft'),
          ),
      ];

  List<Widget> _approvedView(Report report, bool busy, TextStyle? titles) => [
        Text('Approved complaint', style: titles),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: SelectableText('${report.draft!.subject}\n\n${report.draft!.body}'),
          ),
        ),
        TextButton(
          onPressed: busy ? null : () => setState(() => _editing = true),
          child: const Text('Change it'),
        ),
        Text('Choose how to send it yourself', style: titles),
        for (final (index, contact) in report.contacts.indexed)
          Card(
            child: ListTile(
              enabled: !busy,
              leading: Icon(_channels[contact.channel]?.icon ?? Icons.link),
              title: Text('${_channels[contact.channel]?.label}: ${contact.value}'),
              subtitle: Text(
                'Read on ${Uri.parse(contact.sourceUrl).host}, '
                '${MaterialLocalizations.of(context).formatShortDate(contact.checkedAt.toLocal())}',
              ),
              onTap: () => _handOver(index),
            ),
          ),
      ];
}

class _HandoverSheet extends StatelessWidget {
  const _HandoverSheet({required this.handover, required this.device});
  final Handover handover;
  final Device device;

  @override
  Widget build(BuildContext context) {
    final link = handover.link;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(handover.officialContact, style: Theme.of(context).textTheme.titleMedium),
          Notice(handover.note),
          const Text('Photos and videos are not attached for you. Add them in your own app.'),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: () async {
              await Clipboard.setData(
                ClipboardData(text: '${handover.subject}\n\n${handover.body}'),
              );
              if (context.mounted) {
                ScaffoldMessenger.of(context)
                    .showSnackBar(const SnackBar(content: Text('Complaint copied')));
              }
            },
            icon: const Icon(Icons.copy),
            label: const Text('Copy complaint'),
          ),
          FilledButton(
            onPressed: link == null
                ? null
                : () async {
                    final opened = await device.open(link);
                    if (!opened && context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: Text('No app on this phone can open this.')),
                      );
                    }
                  },
            child: Text(link == null ? 'Calling is off in demo mode' : 'Open'),
          ),
        ]),
      ),
    );
  }
}
