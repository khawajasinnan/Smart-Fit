import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/chatbot/widgets/guided_style_flow.dart';

/// 25 Nov 2026: a new chat starts with tap-to-answer cards like the user's UI image.
Future<void> _pump(WidgetTester tester, Widget child) async {
  tester.view.physicalSize = const Size(412 * 3, 1400 * 3);
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(
    theme: AppTheme.lightTheme,
    home: MediaQuery(
      data: const MediaQueryData(size: Size(412, 1400), disableAnimations: true),
      child: Scaffold(body: SingleChildScrollView(child: Padding(padding: const EdgeInsets.all(16), child: child))),
    ),
  ));
}

void main() {
  test('the answers make one clear request for the stylist', () {
    final o = guideSteps[0].options, s = guideSteps[1].options, b = guideSteps[2].options;
    expect(guideMessage({'occasion': o[1], 'style': s[0], 'budget': b[0]}),
        'I need a trendy outfit for a party or event, budget under 3000 PKR. Please show me options.');
    expect(guideMessage({'occasion': guideSteps[0].more[0], 'style': s[4]}),
        'I need an Eastern / traditional outfit for a wedding or mehndi. Please show me options.');
    expect(guideMessage({'budget': b[3]}), 'I need an outfit, budget above 10000 PKR. Please show me options.');
    expect(guideMessage({'occasion': o[4], 'budget': b[4]}), isNull); // "Other" + "Any budget": nothing to go on
  });

  testWidgets('occasion, style, budget, then the outfits are asked for', (tester) async {
    String? sent = 'none';
    await _pump(tester, GuidedStyleFlow(onDone: (m) => sent = m));
    expect(find.text("What's the occasion?"), findsOneWidget);
    for (final label in ['Work / College', 'Party / Event', 'Gym / Sports', 'Casual / Daily Wear', 'Other']) {
      expect(find.text(label), findsOneWidget);
    }
    await tester.tap(find.text('More options'));
    await tester.pump();
    expect(find.text('Wedding / Mehndi'), findsOneWidget);

    await tester.tap(find.text('Next')); // nothing chosen yet: disabled
    await tester.pump();
    expect(find.text("What's the occasion?"), findsOneWidget);

    await tester.tap(find.text('Wedding / Mehndi'));
    await tester.pump();
    await tester.tap(find.text('Next'));
    await tester.pumpAndSettle();
    expect(find.text("What's your style?"), findsOneWidget);
    await tester.tap(find.text('Eastern'));
    await tester.pump();
    await tester.tap(find.text('Next'));
    await tester.pumpAndSettle();
    expect(find.text("What's your budget?"), findsOneWidget);
    await tester.tap(find.text('6,000 - 10,000'));
    await tester.pump();
    await tester.tap(find.text('Show outfits'));
    await tester.pump();
    expect(sent, 'I need an Eastern / traditional outfit for a wedding or mehndi, budget between 6000 and 10000 PKR. '
        'Please show me options.');
  });

  testWidgets('Skip at the start lets the user type instead; later it skips just that question', (tester) async {
    String? sent = 'none';
    await _pump(tester, GuidedStyleFlow(onDone: (m) => sent = m));
    await tester.tap(find.text('Skip'));
    await tester.pump();
    expect(sent, isNull);

    sent = 'none';
    await _pump(tester, GuidedStyleFlow(key: UniqueKey(), onDone: (m) => sent = m));
    await tester.tap(find.text('Casual / Daily Wear'));
    await tester.pump();
    await tester.tap(find.text('Next'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Skip')); // no style
    await tester.pumpAndSettle();
    await tester.tap(find.text('Skip')); // no budget
    await tester.pump();
    expect(sent, 'I need an outfit for casual daily wear. Please show me options.');
  });

  testWidgets('the greeting card names the stylist', (tester) async {
    await _pump(tester, const StylistGreetingCard(name: 'Aiza', body: "Let's find your perfect outfit together."));
    expect(find.textContaining('Hey there!'), findsOneWidget);
    expect(find.textContaining("I'm Aiza, your SmartFit Stylist!", findRichText: true), findsOneWidget);
  });
}
