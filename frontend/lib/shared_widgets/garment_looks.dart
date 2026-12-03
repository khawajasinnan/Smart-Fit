import 'dart:math' as math;

import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

/// One way a 3D garment is shown: the piece in a colourway (21 Nov 2026, the user's request: "show
/// the garments differently every time"). The colours come from a colour matrix laid over the
/// rendered turn (no extra pictures in the app): a hue turn keeps the shading and the embroidery's
/// contrast; a white kurta is tinted instead (a hue turn does nothing to white). Every colourway was
/// checked by eye on the real frames (tool: a Python preview with the same matrices).
@immutable
class GarmentLook {
  const GarmentLook._(this.garment, this.colour, this.matrix);

  final Garment3D garment;

  /// The colour's name, e.g. "Maroon".
  final String colour;

  /// Flutter's 4x5 colour matrix (20 numbers); null = as rendered.
  final List<double>? matrix;

  String get id => '${garment.folder}/$colour';

  /// "Maroon kameez", for screen readers.
  String get label => '$colour ${garment.noun}';

  ColorFilter? get filter => matrix == null ? null : ColorFilter.matrix(matrix!);

  /// Every colourway, the rendered one first for each piece.
  static final List<GarmentLook> all = [
    const GarmentLook._(Garment3D.kameez, 'Teal', null),
    GarmentLook._(Garment3D.kameez, 'Maroon', _shift(170, s: 1.1)),
    GarmentLook._(Garment3D.kameez, 'Royal blue', _shift(55, s: 1.1)),
    GarmentLook._(Garment3D.kameez, 'Mustard', _shift(-125, s: 1.15, v: 1.1)),
    GarmentLook._(Garment3D.kameez, 'Rose', _shift(150, s: 0.95, v: 1.12)),
    const GarmentLook._(Garment3D.kurta, 'White', null),
    GarmentLook._(Garment3D.kurta, 'Sky blue', _tint(0x9CC3EE)),
    GarmentLook._(Garment3D.kurta, 'Mint', _tint(0xA8DDBE)),
    GarmentLook._(Garment3D.kurta, 'Charcoal', _tint(0x3A3A40)),
    GarmentLook._(Garment3D.kurta, 'Maroon', _tint(0x8E2A3A)),
    GarmentLook._(Garment3D.kurta, 'Mustard', _tint(0xE8BE5A)),
    const GarmentLook._(Garment3D.waistcoat, 'Brown', null),
    GarmentLook._(Garment3D.waistcoat, 'Bottle green', _shift(120, s: 1.7)),
    GarmentLook._(Garment3D.waistcoat, 'Plum', _shift(-45, s: 1.6)),
    GarmentLook._(Garment3D.waistcoat, 'Charcoal', _shift(0, s: 0.15, v: 0.95)),
    const GarmentLook._(Garment3D.shirt, 'Sky blue', null),
    GarmentLook._(Garment3D.shirt, 'Pink', _shift(125, v: 1.02)),
    GarmentLook._(Garment3D.shirt, 'Mint', _shift(-75)),
    GarmentLook._(Garment3D.shirt, 'Lilac', _shift(55)),
    GarmentLook._(Garment3D.shirt, 'White', _shift(0, s: 0.12, v: 1.1)),
    const GarmentLook._(Garment3D.jeans, 'Indigo', null),
    GarmentLook._(Garment3D.jeans, 'Black', _shift(0, s: 0.12, v: 0.55)),
    GarmentLook._(Garment3D.jeans, 'Light wash', _shift(0, s: 0.75, v: 1.75)),
    GarmentLook._(Garment3D.jeans, 'Grey', _shift(0, s: 0, v: 1.05)),
    GarmentLook._(Garment3D.jeans, 'Stone', _shift(-175, s: 0.3, v: 2.0)),
  ];

  static List<GarmentLook> of(Garment3D g) => [for (final l in all) if (l.garment == g) l];

  /// The piece as rendered (pieces without colourways, like the dress form, too).
  static GarmentLook base(Garment3D g) {
    final looks = of(g);
    return looks.isEmpty ? GarmentLook._(g, '', null) : looks.first;
  }
}

/// This launch's pieces and colours. Picked once in main() ([loadForLaunch]): each place shows a
/// different piece than last time (when it has a choice) and every piece a different colour than
/// last time. Until then (and in widget tests) everything is as rendered.
class GarmentLooks {
  GarmentLooks._(this._pieces, this._colours);

  /// The pieces each place chooses from.
  static const Map<String, List<Garment3D>> slots = {
    homeTryOn: [Garment3D.kameez, Garment3D.kurta, Garment3D.waistcoat, Garment3D.shirt, Garment3D.jeans],
    onboarding: [Garment3D.kameez, Garment3D.kurta, Garment3D.waistcoat, Garment3D.shirt],
    welcome: [Garment3D.kameez, Garment3D.kurta, Garment3D.waistcoat, Garment3D.jeans, Garment3D.shirt],
  };
  static const String homeTryOn = 'home_tryon';
  static const String onboarding = 'onboarding';
  static const String welcome = 'welcome';

  final Map<String, Garment3D> _pieces;
  final Map<Garment3D, GarmentLook> _colours;

  /// Set in main(); as rendered until then.
  static GarmentLooks current = GarmentLooks._({}, {});

  /// The piece shown in a place this launch.
  Garment3D piece(String slot) => _pieces[slot] ?? slots[slot]!.first;

  /// A piece in this launch's colour.
  GarmentLook look(Garment3D g) => _colours[g] ?? GarmentLook.base(g);

  /// The piece shown in a place, in its colour.
  GarmentLook forSlot(String slot) => look(piece(slot));

  static Future<GarmentLooks> loadForLaunch({math.Random? random}) async {
    final rnd = random ?? math.Random();
    SharedPreferences? prefs;
    try {
      prefs = await SharedPreferences.getInstance();
    } catch (_) {
      // still varied, just not remembered
    }
    String? read(String key) {
      try {
        return prefs?.getString(key);
      } catch (_) {
        return null;
      }
    }

    final colours = <Garment3D, GarmentLook>{};
    for (final g in Garment3D.values) {
      final looks = GarmentLook.of(g);
      if (looks.isNotEmpty) colours[g] = pickOther(looks, (l) => l.id, read('garment_colour.${g.folder}'), rnd);
    }
    final pieces = <String, Garment3D>{
      for (final MapEntry(key: slot, value: options) in slots.entries)
        slot: pickOther(options, (g) => g.folder, read('garment_piece.$slot'), rnd),
    };
    try {
      for (final MapEntry(key: g, value: l) in colours.entries) {
        await prefs?.setString('garment_colour.${g.folder}', l.id);
      }
      for (final MapEntry(key: slot, value: g) in pieces.entries) {
        await prefs?.setString('garment_piece.$slot', g.folder);
      }
    } catch (_) {
      // this launch is still varied
    }
    return GarmentLooks._(pieces, colours);
  }

  /// A random one of [options], never the one whose id was [last] (when there is another).
  static T pickOther<T>(List<T> options, String Function(T) id, String? last, math.Random rnd) {
    final fresh = [for (final o in options) if (id(o) != last) o];
    final from = fresh.isEmpty ? options : fresh;
    return from[rnd.nextInt(from.length)];
  }
}

// Colour matrices (the same arithmetic as CSS's hue-rotate and saturate filters).
const double _lr = 0.2126, _lg = 0.7152, _lb = 0.0722;

List<double> _hue(double degrees) {
  final c = math.cos(degrees * math.pi / 180), s = math.sin(degrees * math.pi / 180);
  return [
    0.213 + c * 0.787 - s * 0.213, 0.715 - c * 0.715 - s * 0.715, 0.072 - c * 0.072 + s * 0.928, 0, 0,
    0.213 - c * 0.213 + s * 0.143, 0.715 + c * 0.285 + s * 0.140, 0.072 - c * 0.072 - s * 0.283, 0, 0,
    0.213 - c * 0.213 - s * 0.787, 0.715 - c * 0.715 + s * 0.715, 0.072 + c * 0.928 + s * 0.072, 0, 0,
    0, 0, 0, 1, 0,
  ];
}

List<double> _saturate(double v) => [
  (1 - v) * _lr + v, (1 - v) * _lg, (1 - v) * _lb, 0, 0,
  (1 - v) * _lr, (1 - v) * _lg + v, (1 - v) * _lb, 0, 0,
  (1 - v) * _lr, (1 - v) * _lg, (1 - v) * _lb + v, 0, 0,
  0, 0, 0, 1, 0,
];

List<double> _scale(double r, double g, double b) => [r, 0, 0, 0, 0, 0, g, 0, 0, 0, 0, 0, b, 0, 0, 0, 0, 0, 1, 0];

/// [a] after [b] (both 4x5).
List<double> _then(List<double> a, List<double> b) {
  final out = List<double>.filled(20, 0);
  for (var r = 0; r < 4; r++) {
    for (var c = 0; c < 5; c++) {
      var v = c == 4 ? a[r * 5 + 4] : 0.0;
      for (var k = 0; k < 4; k++) {
        v += a[r * 5 + k] * b[k * 5 + c];
      }
      out[r * 5 + c] = v;
    }
  }
  return out;
}

/// Turn the hue by [degrees], then saturation x[s], then brightness x[v].
List<double> _shift(double degrees, {double s = 1, double v = 1}) =>
    _then(_scale(v, v, v), _then(_saturate(s), _hue(degrees)));

/// A white garment becomes [rgb]; the shading stays (the rendered white is ~200, so lifted a little).
List<double> _tint(int rgb) {
  double ch(int shift) => ((rgb >> shift) & 0xFF) / 255 * 1.18;
  return _scale(ch(16), ch(8), ch(0));
}
