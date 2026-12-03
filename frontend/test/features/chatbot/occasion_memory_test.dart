import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/chatbot/occasion_memory.dart';
import 'package:smartfit/features/chatbot/screens/ai_stylist_chat_screen.dart';

/// The chat's occasion memory (30 Nov 2026): one occasion per chat, saved when chosen or named, and the
/// stylist asks before changing it.
void main() {
  test('occasions are recognised in English and Roman Urdu', () {
    expect(detectOccasion('I need something for my cousin\'s mehndi')?.label, 'Wedding / Mehndi');
    expect(detectOccasion('shaadi pe kya pehnun?')?.label, 'Wedding / Mehndi');
    expect(detectOccasion('office ke liye formal')?.label, 'Work / College');
    expect(detectOccasion('birthday party tonight')?.label, 'Party / Event');
    expect(detectOccasion('gym wear chahiye')?.label, 'Gym / Sports');
    expect(detectOccasion('Eid ke liye kurta')?.label, 'Eid / Festive');
    expect(detectOccasion('dinner with friends')?.label, 'Dinner / Date night');
    expect(detectOccasion('casual daily wear')?.label, 'Casual / Daily Wear');
  });

  test('no occasion is read where there is none', () {
    expect(detectOccasion('show me black joggers'), isNull);
    expect(detectOccasion('what date is it?'), isNull); // "date" alone isn't a date night
    expect(detectOccasion('a network cable'), isNull); // "work" inside "network" doesn't count
    expect(detectOccasion('workout clothes')?.label, 'Gym / Sports'); // and "workout" isn't "work"
  });

  test('when two are named, the last one wins (people correct themselves)', () {
    expect(detectOccasion('not a party, it is a wedding')?.label, 'Wedding / Mehndi');
  });

  test('the guided cards and the detected names agree', () {
    for (final words in ['work or college', 'a party or event', 'the gym or sports', 'casual daily wear',
        'a wedding or mehndi', 'Eid or a festive day', 'a dinner or date night']) {
      final o = detectOccasion('I need an outfit for $words');
      expect(o, isNotNull, reason: words);
      expect(o!.words, words);
    }
  });

  test('the saved occasion comes back from the chat messages (restart, History)', () {
    expect(savedOccasion([null, {'type': 'scan'}]), isNull);
    expect(
      savedOccasion([
        {'type': occasionNoteType, 'occasion': 'Party / Event'},
        {'type': occasionChangeType, 'from': 'Party / Event', 'to': 'Wedding / Mehndi'},
        {'type': occasionNoteType, 'occasion': 'Wedding / Mehndi'},
      ]),
      'Wedding / Mehndi',
    );
  });

  test('yes / no can be typed instead of tapped', () {
    for (final y in ['yes', 'Haan', 'ji', 'ok', 'change it']) {
      expect(yesOrNo(y), isTrue, reason: y);
    }
    for (final n in ['no', 'Nahi', 'keep it', 'rehne do']) {
      expect(yesOrNo(n), isFalse, reason: n);
    }
    expect(yesOrNo('show me red kurtas'), isNull);
  });

  test('the stylist is told the occasion and its search key is one the search knows', () {
    expect(occasionContext('Party / Event'), contains('OCCASION FOR THIS CHAT'));
    const known = {'office', 'party', 'casual', 'wedding', 'eid', 'date'};
    for (final o in chatOccasions) {
      expect(known, contains(o.searchKey), reason: o.label);
    }
  });

  testWidgets('the change question answers Yes / No, and old questions show no buttons', (tester) async {
    bool? answer;
    Future<void> pump({required bool active}) => tester.pumpWidget(MaterialApp(
          theme: AppTheme.lightTheme,
          home: Scaffold(
            body: OccasionChangeCard(
              from: 'Party / Event',
              to: 'Wedding / Mehndi',
              active: active,
              onAnswer: (v) => answer = v,
            ),
          ),
        ));
    await pump(active: true);
    expect(find.text('Change the occasion?'), findsOneWidget);
    await tester.tap(find.text('Yes, change'));
    expect(answer, isTrue);
    await tester.tap(find.text('No, keep it'));
    expect(answer, isFalse);

    await pump(active: false);
    expect(find.text('Yes, change'), findsNothing);
  });

  testWidgets('the occasion chip shows the saved occasion and opens the change', (tester) async {
    var taps = 0;
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.lightTheme,
      home: Scaffold(body: OccasionChip(label: 'Gym / Sports', onTap: () => taps++)),
    ));
    expect(find.text('Occasion: Gym / Sports'), findsOneWidget);
    await tester.tap(find.text('Occasion: Gym / Sports'));
    expect(taps, 1);
  });
}
