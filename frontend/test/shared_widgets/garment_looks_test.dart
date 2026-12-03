import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/shared_widgets/garment_looks.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

/// A colour matrix applied to one RGB colour (0..255), as Flutter's ColorFilter.matrix does.
List<double> _apply(List<double> m, List<double> rgb) => [
  for (var r = 0; r < 3; r++) m[r * 5] * rgb[0] + m[r * 5 + 1] * rgb[1] + m[r * 5 + 2] * rgb[2] + m[r * 5 + 4],
];

GarmentLook _look(Garment3D g, String colour) => GarmentLook.all.firstWhere((l) => l.garment == g && l.colour == colour);

void main() {
  group('GarmentLook', () {
    test('every piece has its rendered colour first and at least four colourways', () {
      for (final g in [Garment3D.kameez, Garment3D.kurta, Garment3D.waistcoat, Garment3D.shirt, Garment3D.jeans]) {
        final looks = GarmentLook.of(g);
        expect(looks.first.matrix, isNull, reason: g.name);
        expect(looks.length, greaterThanOrEqualTo(4), reason: g.name);
        expect(looks.map((l) => l.id).toSet().length, looks.length, reason: '${g.name}: ids are unique');
      }
      expect(GarmentLook.base(Garment3D.dressform).matrix, isNull); // no colourways: as rendered
    });

    test('a white kurta is tinted to the colour named', () {
      final maroon = _apply(_look(Garment3D.kurta, 'Maroon').matrix!, [200, 200, 200]);
      // 0x8E2A3A scaled by the rendered white (200/255) and lifted x1.18
      expect(maroon[0], closeTo(0x8E * 200 / 255 * 1.18, 0.5));
      expect(maroon[0], greaterThan(maroon[1] * 2)); // clearly red
    });

    test('grey jeans have no colour left; a hue turn keeps a grey grey', () {
      final grey = _apply(_look(Garment3D.jeans, 'Grey').matrix!, [18, 29, 57]);
      expect(grey[0], closeTo(grey[1], 0.01));
      expect(grey[1], closeTo(grey[2], 0.01));
      final turned = _apply(_look(Garment3D.shirt, 'Pink').matrix!, [128, 128, 128]);
      for (final c in turned) {
        expect(c, closeTo(128 * 1.02, 0.6)); // neutral stays neutral (only brighter by 2%)
      }
    });

    test('the teal kameez turns maroon: red comes out strongest', () {
      final maroon = _apply(_look(Garment3D.kameez, 'Maroon').matrix!, [30, 110, 100]);
      expect(maroon[0], greaterThan(maroon[1]));
      expect(maroon[0], greaterThan(maroon[2]));
    });
  });

  group('GarmentLooks', () {
    test('as rendered until main() picks (widget tests see what they always did)', () {
      final looks = GarmentLooks.current;
      expect(looks.piece(GarmentLooks.homeTryOn), Garment3D.kameez);
      expect(looks.forSlot(GarmentLooks.homeTryOn).matrix, isNull);
    });

    test('never the same pick as last time when there is a choice', () {
      final rnd = math.Random(3);
      for (var i = 0; i < 50; i++) {
        expect(GarmentLooks.pickOther(['a', 'b', 'c'], (s) => s, 'b', rnd), isNot('b'));
      }
      expect(GarmentLooks.pickOther(['only'], (s) => s, 'only', rnd), 'only');
    });

    test('each launch shows a different piece in every place and a different colour of every piece', () async {
      SharedPreferences.setMockInitialValues({});
      final first = await GarmentLooks.loadForLaunch(random: math.Random(1));
      for (var launch = 0; launch < 10; launch++) {
        final before = await SharedPreferences.getInstance();
        final lastPieces = {for (final s in GarmentLooks.slots.keys) s: before.getString('garment_piece.$s')};
        final lastColours = {for (final g in Garment3D.values) g: before.getString('garment_colour.${g.folder}')};
        final next = await GarmentLooks.loadForLaunch(random: math.Random(launch + 10));
        for (final slot in GarmentLooks.slots.keys) {
          expect(next.piece(slot).folder, isNot(lastPieces[slot]), reason: slot);
        }
        for (final g in Garment3D.values.where((g) => GarmentLook.of(g).isNotEmpty)) {
          expect(next.look(g).id, isNot(lastColours[g]), reason: g.name);
        }
      }
      expect(first.forSlot(GarmentLooks.homeTryOn).garment, isIn(GarmentLooks.slots[GarmentLooks.homeTryOn]!));
    });
  });
}
