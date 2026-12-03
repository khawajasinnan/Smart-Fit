import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/home/widgets/fit_guide_card.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

/// The 21 Nov 2026 redesign: the 3D garment turntable and Home's fit guide.
Future<void> _pump(WidgetTester tester, Widget child, {bool reduceMotion = true}) async {
  tester.view.physicalSize = const Size(412 * 3, 915 * 3);
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      child: MaterialApp(
        theme: AppTheme.lightTheme,
        home: MediaQuery(
          data: MediaQueryData(size: const Size(412, 915), disableAnimations: reduceMotion),
          child: Scaffold(body: SingleChildScrollView(child: child)),
        ),
      ),
    ),
  );
}

void main() {
  test('every 3D garment names its 48 frames', () {
    for (final g in Garment3D.values) {
      expect(g.frame(0), 'assets/garments/${g.folder}/00.webp');
      expect(g.frame(47), 'assets/garments/${g.folder}/47.webp');
      expect(g.frame(48), g.frame(0)); // the turn wraps around
      expect(g.label, isNotEmpty);
    }
  });

  testWidgets('the spin stands still under reduce motion and tells screen readers what it is', (tester) async {
    await _pump(tester, const SizedBox(height: 300, child: SFGarmentSpin(garment: Garment3D.kameez)));
    await tester.pumpAndSettle();
    expect(tester.hasRunningAnimations, isFalse);
    expect(find.bySemanticsLabel(RegExp('Embroidered kameez with a dupatta, turning in 3D. Drag sideways')), findsOneWidget);
  });

  testWidgets('the spin turns on its own when motion is allowed', (tester) async {
    await _pump(tester, const SizedBox(height: 300, child: SFGarmentSpin(garment: Garment3D.kurta, interactive: false)),
        reduceMotion: false);
    String shown() => ((tester.widget<Image>(find.byType(Image).first).image) as AssetImage).assetName;
    final first = shown();
    // real frames come every ~16 ms; a longer gap (a stutter) is skipped on purpose
    for (var i = 0; i < 40; i++) {
      await tester.pump(const Duration(milliseconds: 50));
    }
    expect(shown(), isNot(first));
  });

  testWidgets('a spin scrolled out of view stops redrawing', (tester) async {
    await _pump(
      tester,
      const Column(
        children: [
          SizedBox(height: 3000), // the spin starts far below the screen
          SizedBox(height: 300, child: SFGarmentSpin(garment: Garment3D.kurta, interactive: false)),
        ],
      ),
      reduceMotion: false,
    );
    String shown() => ((tester.widget<Image>(find.byType(Image).first).image) as AssetImage).assetName;
    final first = shown();
    for (var i = 0; i < 40; i++) {
      await tester.pump(const Duration(milliseconds: 50));
    }
    expect(shown(), first);
  });

  testWidgets('the fit guide shows the cuts of tops, then of jeans', (tester) async {
    await _pump(tester, const FitGuideCard());
    await tester.pumpAndSettle();
    expect(find.text('How each cut sits'), findsOneWidget);
    for (final name in ['Slim', 'Regular', 'Oversized']) {
      expect(find.text(name), findsOneWidget);
    }
    await tester.tap(find.text('Jeans'));
    await tester.pumpAndSettle();
    for (final name in ['Slim', 'Straight', 'Wide leg']) {
      expect(find.text(name), findsOneWidget);
    }
    expect(find.text('Oversized'), findsNothing);
  });

  test('every fit has its picture, its search and plain advice', () {
    for (final f in [...topFits, ...bottomFits]) {
      expect(f.asset, startsWith('assets/garments/fits/'));
      expect(f.search, isNotEmpty);
      expect(f.looks.length, greaterThan(20));
      expect(f.suits.length, greaterThan(10));
      expect(f.sizing.length, greaterThan(5));
    }
  });
}
