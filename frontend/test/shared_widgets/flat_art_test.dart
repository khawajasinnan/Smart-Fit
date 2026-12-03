import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/home/widgets/studio_cards.dart';
import 'package:smartfit/shared_widgets/garment_looks.dart';
import 'package:smartfit/shared_widgets/sf_flat_art.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

/// 25 Nov 2026: simple flat drawings instead of the turning 3D pieces (Home's studio cards, the
/// landing page's showcase, the intro pages).
Future<void> _pump(WidgetTester tester, Widget child) async {
  tester.view.physicalSize = const Size(412 * 3, 915 * 3);
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      child: MaterialApp(
        theme: AppTheme.lightTheme,
        home: MediaQuery(
          data: const MediaQueryData(size: Size(412, 915), disableAnimations: true),
          child: Scaffold(body: SingleChildScrollView(child: child)),
        ),
      ),
    ),
  );
}

void main() {
  test('every piece has a drawing and every colourway a flat colour', () {
    for (final g in Garment3D.values) {
      expect(FlatArt.of(g), isA<FlatArt>());
    }
    for (final look in GarmentLook.all) {
      expect(flatColours.containsKey(look.colour), isTrue, reason: look.colour);
    }
  });

  testWidgets('every drawing paints and tells screen readers what it shows', (tester) async {
    await _pump(
      tester,
      Wrap(children: [
        for (final a in FlatArt.values) SizedBox(width: 100, height: 120, child: SFFlatArt(art: a)),
      ]),
    );
    expect(tester.takeException(), isNull);
    for (final a in FlatArt.values) {
      expect(find.bySemanticsLabel(a.description), findsOneWidget);
    }
  });

  testWidgets('the Home studio cards show drawings, nothing turning in 3D', (tester) async {
    await _pump(tester, StudioSection(onBodyScan: () {}));
    expect(find.byType(SFFlatStage), findsNWidgets(3));
    expect(find.byType(SFGarmentStage), findsNothing);
    expect(find.byType(SFGarmentSpin), findsNothing);
    expect(find.text('Virtual\nTry-On'), findsOneWidget);
  });

  // flutter test test/shared_widgets/flat_art_test.dart --dart-define=FLAT_ART_PREVIEW=<folder>
  const preview = String.fromEnvironment('FLAT_ART_PREVIEW');
  testWidgets('preview sheet', skip: preview.isEmpty, (tester) async {
    final key = GlobalKey();
    final colours = [const Color(0xFF8E2A3A), const Color(0xFF2E8B88), const Color(0xFF7A4E2D),
      const Color(0xFF34497E), const Color(0xFF9CC3EE)];
    await _pump(
      tester,
      RepaintBoundary(
        key: key,
        child: Container(
          width: 412,
          color: SFFlatStage.plum,
          child: Wrap(children: [
            for (final (i, a) in FlatArt.values.indexed)
              SizedBox(width: 137, height: 165,
                  child: Padding(padding: const EdgeInsets.all(6), child: SFFlatArt(art: a, colour: colours[i % 5]))),
          ]),
        ),
      ),
    );
    await tester.runAsync(() async {
      final boundary = key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
      final image = await boundary.toImage(pixelRatio: 2);
      final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
      File('$preview/flat_art.png').writeAsBytesSync(bytes!.buffer.asUint8List());
    });
  });
}
