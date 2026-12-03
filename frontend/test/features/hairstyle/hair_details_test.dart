import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/features/hairstyle/data/hairstyle_models.dart';

/// 24 Nov 2026: named styles with their traits, why each suits the face and the outfit, the face as
/// measured, and what in the photo made it less exact.
void main() {
  final img = base64Encode([0xff, 0xd8, 0xff, 0xd9]);

  test('a style carries its traits and both reasons; the result its face reading and limits', () {
    final r = HairstyleResult.fromJson({
      'face_shape': 'Heart',
      'face_shape_note': '',
      'original_base64': img,
      'default': {
        'hairstyle_id': 'a', 'name': 'Layered Bob', 'colour': '', 'reason': 'r', 'score': 0.82,
        'preview_base64': img, 'traits': 'chin length, layered', 'face_reason': 'Balances your pointed chin.',
        'outfit_reason': 'Relaxed, like your casual outfit.',
      },
      'alternatives': const [],
      'face_analysis': ['Broad forehead', 'Pointed chin'],
      'photo_limits': ['Your head is tilted ...'],
    });
    final s = r.styles.single;
    expect(s.name, 'Layered Bob');
    expect(s.traits, 'chin length, layered');
    expect(s.faceReason, contains('pointed chin'));
    expect(s.outfitReason, contains('casual outfit'));
    expect(r.faceAnalysis, ['Broad forehead', 'Pointed chin']);
    expect(r.photoLimits.single, contains('tilted'));
  });

  test('an older server without them still works', () {
    final r = HairstyleResult.fromJson({
      'face_shape': 'Oval', 'original_base64': img,
      'default': {'hairstyle_id': 'a', 'name': 'X', 'preview_base64': img},
    });
    expect(r.styles.single.traits, isEmpty);
    expect(r.faceAnalysis, isEmpty);
    expect(r.photoLimits, isEmpty);
  });
}
