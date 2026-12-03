import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/utils/standard_size.dart';

/// 2 Dec 2026, the user's report: the chat read "3XL" as XL, and its own size table disagreed with the
/// try-on's. These must give exactly what the backend gives (shared/size_estimate.py standard_size,
/// shared/taxonomy.py _extract_size); the expected sizes below were printed by the backend itself.
void main() {
  test('sizes named in the chat, biggest first', () {
    const cases = {
      '3xl': '3XL', '3 XL chahiye': '3XL', 'size xxxl': '3XL', 'triple xl': '3XL',
      '4xl': '4XL', '2xl': 'XXL', 'xxl': 'XXL', 'double xl': 'XXL',
      'XL': 'XL', 'extra large': 'XL', 'x-large': 'XL',
      'large': 'L', 'mera size m hai': 'M', 'small': 'S', 'xs': 'XS',
    };
    cases.forEach((text, size) => expect(sizeInText(text), size, reason: text));
    for (final none in ['kurta for eid', 'white shirt under 5000', "what's new", '']) {
      expect(sizeInText(none), isNull, reason: none);
    }
  });

  test('the profile size is the backend\'s', () {
    expect(standardSize(gender: 'Male', chestCm: 96, waistCm: 82), 'M');
    expect(standardSize(gender: 'Male', chestCm: 112, waistCm: 100), 'XXL');
    expect(standardSize(gender: 'Male', chestCm: 120, waistCm: 95), '3XL'); // the larger of chest and waist
    expect(standardSize(gender: 'Male', usualSize: 'XL', chestCm: 120, waistCm: 110), 'XL'); // the size they buy wins
    expect(standardSize(gender: 'Female', chestCm: 90, waistCm: 72, hipCm: 110), 'XL'); // women: hip counts
    expect(standardSize(gender: 'Female', heightCm: 160, weightKg: 80), 'XL');
    expect(standardSize(gender: 'Male', heightCm: 175, weightKg: 72), 'M');
    expect(standardSize(gender: 'Male'), isNull);
    expect(standardSize(gender: 'Female', usualSize: 'S-M'), 'M');
    expect(standardSize(gender: 'Male', chestCm: 140), '4XL');
    expect(standardSize(gender: 'Male', usualSize: '3XL'), '3XL');
  });
}
