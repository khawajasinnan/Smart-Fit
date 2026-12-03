import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/home/widgets/home_cards.dart';
import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';

/// 1 Dec 2026, the user: "if a woman is logged in it should show Aiza, but the home page shows Zeno's tip
/// of the day". The card was drawn before the profile's gender switched the stylist, and never again.
void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    StylistChoice.reset();
  });
  tearDown(StylistChoice.reset);

  testWidgets("the tip card switches to Aiza when a woman's profile arrives", (tester) async {
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.lightTheme,
      home: const MediaQuery(
        data: MediaQueryData(disableAnimations: true),
        child: Scaffold(body: SingleChildScrollView(child: ZaynTipCard())),
      ),
    ));
    expect(find.text("Zeno's tip of the day"), findsOneWidget);

    StylistChoice.setGender('Female'); // what the router's guard reports once the profile loads
    await tester.pump(); // the microtask that applies it
    await tester.pump();

    expect(find.text("Aiza's tip of the day"), findsOneWidget);
    expect(find.text('Ask Aiza'), findsOneWidget);
    expect(find.textContaining('Zeno'), findsNothing);
  });

  testWidgets("a stylist picked in Settings wins over the gender", (tester) async {
    await StylistChoice.choose(StylistSetting.zayn);
    StylistChoice.setGender('Female');
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.lightTheme,
      home: const MediaQuery(
        data: MediaQueryData(disableAnimations: true),
        child: Scaffold(body: SingleChildScrollView(child: ZaynTipCard())),
      ),
    ));
    await tester.pump();
    expect(find.text("Zeno's tip of the day"), findsOneWidget);
  });
}
