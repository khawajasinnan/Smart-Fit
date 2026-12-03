import 'package:flutter/material.dart';

/// The chat's occasion memory (30 Nov 2026, the user: "when user clicks it should be saved on the
/// chat memory ... the occasion should be remembered or you can ask if you want to change it").
///
/// One occasion per chat. Picking an occasion card, or naming one in a message when none is saved yet,
/// saves it; it is stored as a small note in the chat's messages (so it survives an app restart and is
/// there again when the chat is opened from History). Naming a DIFFERENT occasion later makes the
/// stylist ask first ("Change the occasion from Party / Event to Wedding / Mehndi?", the user's choice).
/// Every reply and every product search then uses the saved occasion.
@immutable
class ChatOccasion {
  const ChatOccasion(this.label, this.icon, this.words, this.pattern, this.searchKey);

  /// Shown on the cards and the chip ("Party / Event").
  final String label;
  final IconData icon;

  /// How it reads in a sentence and in the product search ("a party or event").
  final String words;

  /// Whole words that name it, English and Roman Urdu.
  final String pattern;

  /// The occasion the product search understands (backend taxonomy EVENT_GARMENTS keys).
  final String searchKey;
}

/// Same order and labels as the occasion cards of the guided start (guided_style_flow.dart).
const List<ChatOccasion> chatOccasions = [
  ChatOccasion('Work / College', Icons.work_rounded, 'work or college',
      r'office|work|job|college|university|uni|class(es)?|interview|presentation|meeting|naukri|daftar', 'office'),
  ChatOccasion('Party / Event', Icons.celebration_rounded, 'a party or event',
      r'party|parties|birthday|events?|function|get[- ]?together|dawat|concert|farewell|welcome party', 'party'),
  ChatOccasion('Gym / Sports', Icons.fitness_center_rounded, 'the gym or sports',
      r'gym|workout|sports?|cricket|football|running|jogging|yoga|training|exercise', 'casual'),
  ChatOccasion('Casual / Daily Wear', Icons.weekend_rounded, 'casual daily wear',
      r'casual|daily|everyday|every day|roz|rozana|hangout|hang out|chill|weekend', 'casual'),
  ChatOccasion('Wedding / Mehndi', Icons.favorite_rounded, 'a wedding or mehndi',
      r'wedding|shaadi|shadi|mehndi|mehendi|mayun|mayon|dholki|baraat|barat|walima|valima|nikah|nikkah|engagement|mangni', 'wedding'),
  ChatOccasion('Eid / Festive', Icons.nightlight_round, 'Eid or a festive day',
      r'eid|eid ul fitr|eid ul adha|festive|festival|chand raat|jummah|jumma|friday prayer', 'eid'),
  ChatOccasion('Dinner / Date night', Icons.restaurant_rounded, 'a dinner or date night',
      r'dinner|date night|on a date|date pe|date par|lunch|brunch|restaurant', 'date'),
];

/// The note saved in the chat when the occasion is set (ChatMessageModel.metadata['type']).
const String occasionNoteType = 'occasion';

/// The stylist's question when a different occasion is named (metadata type, with 'from' / 'to').
const String occasionChangeType = 'occasion_change';

ChatOccasion? occasionByLabel(String? label) {
  for (final o in chatOccasions) {
    if (o.label == label) return o;
  }
  return null;
}

/// The occasion a message names, or null. When it names two, the LAST one wins ("not a party, it's a
/// wedding"): people correct themselves at the end.
ChatOccasion? detectOccasion(String text) {
  final lower = ' ${text.toLowerCase()} ';
  ChatOccasion? best;
  var bestAt = -1;
  for (final o in chatOccasions) {
    for (final m in RegExp('(?<![a-z])(${o.pattern})(?![a-z])').allMatches(lower)) {
      if (m.start > bestAt) {
        bestAt = m.start;
        best = o;
      }
    }
  }
  return best;
}

/// The occasion saved in a chat: the latest occasion note in its messages.
String? savedOccasion(Iterable<Map<String, dynamic>?> metadata) {
  String? found;
  for (final m in metadata) {
    if (m?['type'] == occasionNoteType && m?['occasion'] is String) found = m!['occasion'] as String;
  }
  return found;
}

/// "Yes" / "No" typed instead of tapped (English and Roman Urdu); null when it's neither.
bool? yesOrNo(String text) {
  final t = text.trim().toLowerCase();
  if (RegExp(r'^(yes|yeah|yep|y|ok|okay|sure|haan|han|ji|ji haan|jee|change( it)?|badal do|kar do)\b').hasMatch(t)) {
    return true;
  }
  if (RegExp(r'^(no|nope|n|nah|nahi|nahin|na|mat|keep( it)?|rehne do|same)\b').hasMatch(t)) return false;
  return null;
}

/// The line the stylist is given for every reply ("the occasion for this chat").
String occasionContext(String label) {
  final o = occasionByLabel(label);
  return 'OCCASION FOR THIS CHAT (chosen by the user and saved; keep it for every outfit unless the app '
      'tells you it changed): $label${o == null ? '' : ' (${o.words})'}.';
}
