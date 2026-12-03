import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/features/profile/data/services/cv_analysis_api_service.dart';
import 'package:smartfit/features/profile/widgets/body_silhouette.dart';

import '../../helpers/fake_dio_adapter.dart';

/// The profile photo check (1 Dec 2026): one real person, face visible, head to knees; a usable
/// photo comes back with its body analysis, which fills the body shape.
void main() {
  group('checkProfilePhoto', () {
    test('a usable photo comes back with its analysis', () async {
      final adapter = FakeDioAdapter((_) => {
            'ok': true,
            'people': 1,
            'analysis': {'success': true, 'body_shape': 'Pear', 'estimated_chest_cm': 88.0},
          });
      final check = await CvAnalysisApiService(fakeDio(adapter))
          .checkProfilePhoto(imageBase64: 'abc', gender: 'Female', heightCm: 160);
      expect(check.ok, isTrue);
      expect(check.unavailable, isFalse);
      expect(check.analysis?.bodyShape, 'Pear');
      expect(adapter.requests.single.path, endsWith('/profile/photo-check'));
      expect(adapter.requests.single.data, {'image_base64': 'abc', 'gender': 'Female', 'height_cm': 160.0});
    });

    test('a refused photo carries the reason to show', () async {
      final adapter = FakeDioAdapter((_) => {
            'ok': false,
            'code': 'BODY_CUT_OFF',
            'message': 'Your photo stops above the knees.',
          });
      final check = await CvAnalysisApiService(fakeDio(adapter)).checkProfilePhoto(imageBase64: 'abc');
      expect(check.ok, isFalse);
      expect(check.code, 'BODY_CUT_OFF');
      expect(check.message, contains('knees'));
      expect(check.analysis, isNull);
    });

    test('a photo the server cannot open is refused, not "unavailable"', () async {
      final adapter = FakeDioAdapter((_) => {
            'error': {'code': 'INVALID_IMAGE', 'message': 'bad'},
          })..status = 422;
      final check = await CvAnalysisApiService(fakeDio(adapter)).checkProfilePhoto(imageBase64: 'abc');
      expect(check.ok, isFalse);
      expect(check.unavailable, isFalse);
      expect(check.code, 'INVALID_IMAGE');
    });

    test('server down or offline: unavailable, so the user is not locked out', () async {
      final down = FakeDioAdapter((_) => {'error': {'code': 'MODEL_UNAVAILABLE'}})..status = 503;
      expect((await CvAnalysisApiService(fakeDio(down)).checkProfilePhoto(imageBase64: 'abc')).unavailable, isTrue);
      final offline = FakeDioAdapter((o) => throw DioException.connectionError(requestOptions: o, reason: 'offline'));
      expect((await CvAnalysisApiService(fakeDio(offline)).checkProfilePhoto(imageBase64: 'abc')).unavailable, isTrue);
    });
  });

  test("the analysis's shape lands on a shape of the user's own list", () {
    for (final shape in ['Hourglass', 'Pear', 'Apple', 'Rectangle', 'Inverted Triangle']) {
      expect(womenBodyShapes, contains(shapeForGender(shape, 'Female')));
      expect(menBodyShapes, contains(shapeForGender(shape, 'Male')));
    }
    expect(shapeForGender('Pear', 'Female'), 'Pear');
    expect(shapeForGender('Pear', 'Male'), 'Triangle');
    expect(shapeForGender('Apple', 'Male'), 'Oval');
    expect(shapeForGender('Inverted Triangle', 'Female'), 'Inverted triangle');
  });
}
