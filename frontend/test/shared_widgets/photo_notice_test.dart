import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/shared_widgets/photo_notice.dart';

/// 24 Nov 2026: what makes a good photo is shown before the camera opens, until "Don't show again".
void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  Future<bool?> open(WidgetTester tester, PhotoNoticeKind kind) async {
    bool? result;
    await tester.pumpWidget(MaterialApp(
      home: Builder(
        builder: (context) => Scaffold(
          body: TextButton(
            onPressed: () async => result = await showPhotoNotice(context, kind: kind),
            child: const Text('add photo'),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('add photo'));
    await tester.pumpAndSettle();
    return result;
  }

  testWidgets('try-on: recommended and avoid tips, then the camera may open', (tester) async {
    await open(tester, PhotoNoticeKind.tryOn);
    expect(find.text('Head to toe, standing straight'), findsOneWidget);
    expect(find.text('Several people'), findsOneWidget);
    expect(find.text('Face covered (mask, sunglasses)'), findsOneWidget);
    await tester.tap(find.text('Got it'));
    await tester.pumpAndSettle();
    expect(find.text('Got it'), findsNothing);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getBool(PhotoNoticeKind.tryOn.prefsKey), isNull); // shown again next time
  });

  testWidgets("hairstyle: asks for the hairline; \"Don't show again\" is remembered", (tester) async {
    await open(tester, PhotoNoticeKind.hairstyle);
    expect(find.text('Forehead and hairline visible'), findsOneWidget);
    await tester.tap(find.text("Don't show again"));
    await tester.pump();
    await tester.tap(find.text('Got it'));
    await tester.pumpAndSettle();
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getBool(PhotoNoticeKind.hairstyle.prefsKey), isTrue);
    expect(prefs.getBool(PhotoNoticeKind.tryOn.prefsKey), isNull); // each notice on its own
  });

  testWidgets('once hidden, it goes straight on', (tester) async {
    SharedPreferences.setMockInitialValues({PhotoNoticeKind.tryOn.prefsKey: true});
    await open(tester, PhotoNoticeKind.tryOn);
    expect(find.text('Got it'), findsNothing);
  });
}
