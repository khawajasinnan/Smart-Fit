/// The user's clothing size, worked out EXACTLY as the backend does (backend/shared/size_estimate.py
/// standard_size and shared/taxonomy.py _extract_size), so the chat, the product cards and the try-on
/// all use one size (2 Dec 2026, the user's report: the chat read "3XL" as XL and its own chest-only
/// table disagreed with the try-on's, which then called the shown products "not available in 3XL").
library;

/// Sizes small to large, in the backend's names.
const letterOrder = ['XXS', 'XS', 'S', 'M', 'L', 'XL', 'XXL', '3XL', '4XL'];

typedef _Range = (double, double);

const Map<String, Map<String, _Range>> _male = {
  'XS': {'chest': (84, 88), 'waist': (70, 74)},
  'S': {'chest': (88, 93), 'waist': (74, 79)},
  'M': {'chest': (93, 98), 'waist': (79, 84)},
  'L': {'chest': (98, 104), 'waist': (84, 90)},
  'XL': {'chest': (104, 110), 'waist': (90, 96)},
  'XXL': {'chest': (110, 118), 'waist': (96, 104)},
  '3XL': {'chest': (118, 126), 'waist': (104, 112)},
  '4XL': {'chest': (126, 134), 'waist': (112, 120)},
};

const Map<String, Map<String, _Range>> _female = {
  'XS': {'chest': (76, 82), 'waist': (60, 64), 'hip': (84, 88)},
  'S': {'chest': (82, 87), 'waist': (64, 69), 'hip': (88, 93)},
  'M': {'chest': (87, 92), 'waist': (69, 74), 'hip': (93, 98)},
  'L': {'chest': (92, 98), 'waist': (74, 80), 'hip': (98, 104)},
  'XL': {'chest': (98, 106), 'waist': (80, 88), 'hip': (104, 112)},
  'XXL': {'chest': (106, 114), 'waist': (88, 96), 'hip': (112, 120)},
  '3XL': {'chest': (114, 122), 'waist': (96, 104), 'hip': (120, 128)},
  '4XL': {'chest': (122, 130), 'waist': (104, 112), 'hip': (128, 136)},
};

bool _isFemale(String? gender) {
  final g = (gender ?? '').trim().toLowerCase();
  return const {'female', 'woman', 'women', 'f', 'girl'}.contains(g);
}

String _sizeFor(Map<String, Map<String, _Range>> chart, String part, double value) {
  for (final e in chart.entries) {
    final (low, high) = e.value[part]!;
    if (low <= value && value <= high) return e.key;
  }
  final first = chart.keys.first;
  return value < chart[first]![part]!.$1 ? first : chart.keys.last;
}

String _larger(Iterable<String> sizes) =>
    sizes.reduce((a, b) => letterOrder.indexOf(a) >= letterOrder.indexOf(b) ? a : b);

// biggest first, whole words: "3xl" / "3 XL" is never read as "XL"
final _sizeWords = <(String, RegExp)>[
  ('4XL', RegExp(r'\b(?:4\s*xl|xxxxl|4\s*x\s*l)\b')),
  ('3XL', RegExp(r'\b(?:3\s*xl|xxxl|triple\s*xl|3\s*x\s*l)\b')),
  ('XXL', RegExp(r'\b(?:2\s*xl|xxl|double\s*xl|xx[\s-]*large|2\s*x\s*l)\b')),
  ('XL', RegExp(r'\b(?:xl|x[\s-]*large|extra[\s-]*large)\b')),
  ('XS', RegExp(r'\b(?:xs|x[\s-]*small|extra[\s-]*small)\b')),
  ('L', RegExp(r"\b(?:large|size\s*l|l\s*size)\b|(?<![\w/])l(?![\w/])")),
  ('M', RegExp(r"\b(?:medium|size\s*m|m\s*size)\b|(?<![\w/])m(?![\w/])")),
  ('S', RegExp(r"\b(?:small|size\s*s|s\s*size)\b|(?<![\w/'])s(?![\w/'])")),
];

/// The size named in [text] ("3 XL chahiye" -> "3XL", "extra large" -> "XL"); null when none.
String? sizeInText(String? text) {
  final t = (text ?? '').toLowerCase();
  for (final (size, rx) in _sizeWords) {
    if (rx.hasMatch(t)) return size;
  }
  return null;
}

/// The user's standard size: the size they say they buy ("usual size"), else the largest of what
/// their chest, waist and (women) hip give, else their BMI; null with nothing to go on.
String? standardSize({
  String? gender,
  String? usualSize,
  double? chestCm,
  double? waistCm,
  double? hipCm,
  double? heightCm,
  double? weightKg,
}) {
  final usual = sizeInText(usualSize);
  if (usual != null) return usual;
  final chart = _isFemale(gender) ? _female : _male;
  final parts = <(String, double?)>[('chest', chestCm), ('waist', waistCm), if (chart == _female) ('hip', hipCm)];
  final sizes = [
    for (final (part, v) in parts)
      if (v != null && v > 0) _sizeFor(chart, part, v),
  ];
  if (sizes.isNotEmpty) return _larger(sizes);
  if (heightCm != null && weightKg != null && heightCm > 0 && weightKg > 0) {
    final bmi = weightKg / ((heightCm / 100) * (heightCm / 100));
    for (final (limit, label) in const [(18.5, 'XS'), (22.0, 'S'), (25.0, 'M'), (28.0, 'L'), (32.0, 'XL'), (36.0, 'XXL')]) {
      if (bmi < limit) return label;
    }
    return '3XL';
  }
  return null;
}
