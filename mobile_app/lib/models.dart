/// The parts of the backend's answers that the app shows.
library;

class Contact {
  Contact.fromJson(Map<String, dynamic> json)
      : channel = json['channel'] as String,
        value = json['value'] as String,
        sourceUrl = json['source_url'] as String,
        checkedAt = DateTime.parse(json['checked_at'] as String);

  final String channel;
  final String value;
  final String sourceUrl;
  final DateTime checkedAt;
}

class Draft {
  Draft.fromJson(Map<String, dynamic> json)
      : subject = json['subject'] as String,
        body = json['body'] as String,
        version = json['version'] as int,
        writtenBy = json['written_by'] as String;

  final String subject;
  final String body;
  final int version;
  final String writtenBy;
}

class Report {
  Report.fromJson(Map<String, dynamic> json)
      : id = json['id'] as String,
        status = json['status'] as String,
        message = json['message'] as String?,
        emergencyMessage = json['emergency']?['message'] as String?,
        summary = json['analysis']?['summary'] as String?,
        question = json['analysis']?['clarification_question'] as String?,
        authorityName = json['authority']?['authority_name'] as String?,
        authorityReason = json['authority']?['reason'] as String?,
        contacts = [
          for (final contact in json['authority']?['contacts'] as List? ?? [])
            Contact.fromJson(contact as Map<String, dynamic>),
        ],
        draft =
            json['draft'] == null ? null : Draft.fromJson(json['draft'] as Map<String, dynamic>);

  final String id;
  final String status;
  final String? message;
  final String? emergencyMessage;
  final String? summary;
  final String? question;
  final String? authorityName;
  final String? authorityReason;
  final List<Contact> contacts;
  final Draft? draft;
}

class Handover {
  Handover.fromJson(Map<String, dynamic> json)
      : channel = json['channel'] as String,
        officialContact = json['official_contact'] as String,
        link = json['link'] as String?,
        subject = json['subject'] as String,
        body = json['body'] as String,
        note = json['note'] as String;

  final String channel;
  final String officialContact;

  /// Null in demo mode for phone numbers, so nobody is called by mistake.
  final String? link;
  final String subject;
  final String body;
  final String note;
}
