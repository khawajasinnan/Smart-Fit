import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/shared_widgets/garment_looks.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

/// Simple flat drawings (25 Nov 2026, the user's choice): the Home studio cards, the landing page's
/// showcase and the intro pages show these instead of the turning 3D pieces. Drawn in code (no
/// pictures to download), in the app's plum / rose / cream, the garment in this launch's colour.
enum FlatArt {
  bodyScan('A dress form with a tape measure'),
  tryOn('A kameez on a hanger'),
  hairstyle('A face with a bob haircut'),
  kameez('A kameez'),
  kurta('A kurta'),
  waistcoat('A waistcoat over a kurta'),
  jeans('A pair of jeans'),
  shirt('A shirt');

  const FlatArt(this.description);

  final String description;

  /// The drawing of a 3D piece (the showcase and intro pages pick pieces as Garment3D).
  static FlatArt of(Garment3D g) => switch (g) {
    Garment3D.kameez => kameez,
    Garment3D.kurta => kurta,
    Garment3D.waistcoat => waistcoat,
    Garment3D.jeans => jeans,
    Garment3D.shirt => shirt,
    Garment3D.dressform => bodyScan,
    Garment3D.hairhead => hairstyle,
  };
}

/// Flat colours for the colourways in GarmentLook (same names).
const Map<String, Color> flatColours = {
  'Teal': Color(0xFF2E8B88),
  'Maroon': Color(0xFF8E2A3A),
  'Royal blue': Color(0xFF3553B5),
  'Mustard': Color(0xFFE0B044),
  'Rose': Color(0xFFE58FA8),
  'White': Color(0xFFF4F1EA),
  'Sky blue': Color(0xFF9CC3EE),
  'Mint': Color(0xFFA8DDBE),
  'Charcoal': Color(0xFF45454C),
  'Brown': Color(0xFF7A4E2D),
  'Bottle green': Color(0xFF1F6B45),
  'Plum': Color(0xFF7A3468),
  'Pink': Color(0xFFF2A7C3),
  'Lilac': Color(0xFFC5B3E6),
  'Indigo': Color(0xFF34497E),
  'Black': Color(0xFF2A2A30),
  'Light wash': Color(0xFF8FB0D6),
  'Grey': Color(0xFF8A8D93),
  'Stone': Color(0xFFCFC4B0),
};

/// The flat colour of a look (its colourway), or the piece's own default.
Color flatColourOf(GarmentLook look) => flatColours[look.colour] ?? _defaults[look.garment] ?? AppColors.roseSoft;

const Map<Garment3D, Color> _defaults = {
  Garment3D.kameez: Color(0xFF2E8B88),
  Garment3D.kurta: Color(0xFFF4F1EA),
  Garment3D.waistcoat: Color(0xFF7A4E2D),
  Garment3D.shirt: Color(0xFF9CC3EE),
  Garment3D.jeans: Color(0xFF34497E),
};

/// A flat stage: the logo pink of the cards (ink text on it), no spotlight, no movement.
class SFFlatStage extends StatelessWidget {
  const SFFlatStage({
    super.key,
    required this.art,
    this.colour,
    this.alignment = Alignment.center,
    this.widthFactor = 1,
    this.padding = const EdgeInsets.fromLTRB(0, 14, 0, 10),
    this.semanticsLabel,
  });

  final FlatArt art;
  final Color? colour;
  final Alignment alignment;
  final double widthFactor;
  final EdgeInsets padding;
  final String? semanticsLabel;

  static const Color plum = SFGarmentStage.plum;

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: SFGarmentStage.colours(context).$1,
      child: Padding(
        padding: padding,
        child: Align(
          alignment: alignment,
          child: FractionallySizedBox(
            widthFactor: widthFactor,
            child: SFFlatArt(art: art, colour: colour, semanticsLabel: semanticsLabel),
          ),
        ),
      ),
    );
  }
}

/// One flat drawing, scaled to fit its box (5:6), centred.
class SFFlatArt extends StatelessWidget {
  const SFFlatArt({super.key, required this.art, this.colour, this.semanticsLabel});

  final FlatArt art;

  /// The garment's colour (tryOn and the garments); the other drawings have their own.
  final Color? colour;
  final String? semanticsLabel;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      image: true,
      label: semanticsLabel ?? art.description,
      child: AspectRatio(
        aspectRatio: _w / _h,
        child: CustomPaint(painter: FlatArtPainter(art, colour ?? const Color(0xFF2E8B88))),
      ),
    );
  }
}

const double _w = 200, _h = 240;
const Color _cream = Color(0xFFF6EBDD);
const Color _skin = Color(0xFFE2B08E);
const Color _hair = Color(0xFF2B1D1A);
const Color _ink = Color(0xFF17131F); // the logo's ink

class FlatArtPainter extends CustomPainter {
  FlatArtPainter(this.art, this.colour);

  final FlatArt art;
  final Color colour;

  @override
  void paint(Canvas canvas, Size size) {
    final s = (size.width / _w).clamp(0.0, size.height / _h);
    canvas.save();
    canvas.translate((size.width - _w * s) / 2, (size.height - _h * s) / 2);
    canvas.scale(s);
    switch (art) {
      case FlatArt.bodyScan:
        _bodyScan(canvas);
      case FlatArt.tryOn:
        _hanger(canvas);
        canvas.save();
        canvas.translate(20, 34);
        canvas.scale(0.8);
        _kameez(canvas, colour);
        canvas.restore();
      case FlatArt.hairstyle:
        _hairstyle(canvas);
      case FlatArt.kameez:
        _kameez(canvas, colour);
      case FlatArt.kurta:
        _kurta(canvas, colour);
      case FlatArt.waistcoat:
        _kurta(canvas, _cream, buttons: false);
        _waistcoat(canvas, colour);
      case FlatArt.jeans:
        _jeans(canvas, colour);
      case FlatArt.shirt:
        _shirt(canvas, colour);
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(FlatArtPainter old) => old.art != art || old.colour != colour;

  // ── helpers ──────────────────────────────────────────────────────────────

  static Paint _fill(Color c) => Paint()..color = c;

  static Paint _line(Color c, [double w = 2.2]) => Paint()
    ..color = c
    ..style = PaintingStyle.stroke
    ..strokeWidth = w
    ..strokeCap = StrokeCap.round
    ..strokeJoin = StrokeJoin.round;

  /// Darker edge of a fill (lighter for very dark colours, so it still shows on plum).
  static Color _edge(Color c) {
    final hsl = HSLColor.fromColor(c);
    return hsl.lightness < 0.25
        ? hsl.withLightness((hsl.lightness + 0.25).clamp(0, 1)).toColor()
        : hsl.withLightness((hsl.lightness - 0.18).clamp(0, 1)).toColor();
  }

  static Color _shade(Color c) => Color.lerp(c, Colors.black, 0.16)!;

  static void _shape(Canvas canvas, Path p, Color c) {
    canvas.drawPath(p, _fill(c));
    canvas.drawPath(p, _line(_edge(c)));
  }

  // ── garments (centre x = 100) ────────────────────────────────────────────

  /// A long tunic with long sleeves, flaring to the knee, side slits and an embroidered neckline.
  static void _kameez(Canvas canvas, Color c) {
    final body = Path()
      ..moveTo(84, 26)
      ..lineTo(56, 36)
      ..lineTo(26, 112)
      ..lineTo(43, 118)
      ..lineTo(65, 70)
      ..lineTo(60, 150)
      ..lineTo(52, 214)
      ..quadraticBezierTo(100, 220, 148, 214)
      ..lineTo(140, 150)
      ..lineTo(135, 70)
      ..lineTo(157, 118)
      ..lineTo(174, 112)
      ..lineTo(144, 36)
      ..lineTo(116, 26)
      ..quadraticBezierTo(100, 46, 84, 26)
      ..close();
    _shape(canvas, body, c);
    final shade = _line(_shade(c), 2);
    canvas.drawLine(const Offset(57, 180), const Offset(55, 214), shade); // side slits
    canvas.drawLine(const Offset(143, 180), const Offset(145, 214), shade);
    canvas.drawLine(const Offset(100, 37), const Offset(100, 82), shade); // placket
    final gold = _fill(AppColors.gold);
    for (final d in const [Offset(88, 32), Offset(94, 38), Offset(106, 38), Offset(112, 32), Offset(100, 50),
      Offset(100, 60), Offset(100, 70)]) {
      canvas.drawCircle(d, 2.2, gold);
    }
    final hem = _line(AppColors.gold, 2.4);
    canvas.drawLine(const Offset(54, 207), const Offset(146, 207), hem);
    canvas.drawLine(const Offset(29, 108), const Offset(43, 113), hem); // cuffs
    canvas.drawLine(const Offset(157, 113), const Offset(171, 108), hem);
  }

  /// A straighter tunic with a band collar and buttons.
  static void _kurta(Canvas canvas, Color c, {bool buttons = true}) {
    final body = Path()
      ..moveTo(86, 24)
      ..lineTo(58, 34)
      ..lineTo(30, 110)
      ..lineTo(46, 116)
      ..lineTo(66, 68)
      ..lineTo(64, 206)
      ..lineTo(136, 206)
      ..lineTo(134, 68)
      ..lineTo(154, 116)
      ..lineTo(170, 110)
      ..lineTo(142, 34)
      ..lineTo(114, 24)
      ..close();
    _shape(canvas, body, c);
    final collar = RRect.fromRectAndRadius(const Rect.fromLTRB(86, 18, 114, 28), const Radius.circular(3));
    canvas.drawRRect(collar, _fill(c));
    canvas.drawRRect(collar, _line(_edge(c), 2));
    final shade = _line(_shade(c), 2);
    canvas.drawLine(const Offset(100, 28), const Offset(100, 78), shade);
    canvas.drawLine(const Offset(66, 176), const Offset(66, 206), shade);
    canvas.drawLine(const Offset(134, 176), const Offset(134, 206), shade);
    if (buttons) {
      for (final y in const [38.0, 52.0, 66.0]) {
        canvas.drawCircle(Offset(104, y), 2.4, _fill(_edge(c)));
      }
    }
  }

  /// A sleeveless waistcoat (open V, buttons, pockets), drawn over a kurta.
  static void _waistcoat(Canvas canvas, Color c) {
    final vest = Path()
      ..moveTo(84, 22)
      ..lineTo(62, 32)
      ..quadraticBezierTo(70, 58, 62, 82)
      ..lineTo(64, 164)
      ..lineTo(98, 176)
      ..lineTo(100, 104)
      ..lineTo(102, 176)
      ..lineTo(136, 164)
      ..lineTo(138, 82)
      ..quadraticBezierTo(130, 58, 138, 32)
      ..lineTo(116, 22)
      ..lineTo(100, 100)
      ..close();
    _shape(canvas, vest, c);
    for (final y in const [116.0, 132.0, 148.0, 164.0]) {
      canvas.drawCircle(Offset(100, y), 2.6, _fill(AppColors.gold));
    }
    final pocket = _line(_edge(c), 2);
    canvas.drawLine(const Offset(72, 128), const Offset(88, 126), pocket);
    canvas.drawLine(const Offset(112, 126), const Offset(128, 128), pocket);
    canvas.drawLine(const Offset(112, 74), const Offset(126, 72), pocket);
  }

  /// A collared shirt with a curved hem, buttons and cuffs.
  static void _shirt(Canvas canvas, Color c) {
    final body = Path()
      ..moveTo(84, 28)
      ..lineTo(56, 38)
      ..lineTo(28, 120)
      ..lineTo(45, 126)
      ..lineTo(66, 74)
      ..lineTo(64, 176)
      ..quadraticBezierTo(82, 186, 100, 180)
      ..quadraticBezierTo(118, 186, 136, 176)
      ..lineTo(134, 74)
      ..lineTo(155, 126)
      ..lineTo(172, 120)
      ..lineTo(144, 38)
      ..lineTo(116, 28)
      ..close();
    _shape(canvas, body, c);
    final edge = _edge(c);
    final left = Path()
      ..moveTo(84, 24)
      ..lineTo(100, 34)
      ..lineTo(90, 48)
      ..lineTo(80, 32)
      ..close();
    final right = Path()
      ..moveTo(116, 24)
      ..lineTo(100, 34)
      ..lineTo(110, 48)
      ..lineTo(120, 32)
      ..close();
    for (final p in [left, right]) {
      canvas.drawPath(p, _fill(Color.lerp(c, Colors.white, 0.25)!));
      canvas.drawPath(p, _line(edge, 2));
    }
    canvas.drawLine(const Offset(100, 34), const Offset(100, 180), _line(_shade(c), 2));
    for (final y in const [56.0, 80.0, 104.0, 128.0, 152.0]) {
      canvas.drawCircle(Offset(103, y), 2.3, _fill(edge));
    }
    final cuff = _line(edge, 3);
    canvas.drawLine(const Offset(31, 113), const Offset(47, 119), cuff);
    canvas.drawLine(const Offset(153, 119), const Offset(169, 113), cuff);
  }

  /// Jeans: waistband, fly, pockets, two straight legs with hems.
  static void _jeans(Canvas canvas, Color c) {
    final legs = Path()
      ..moveTo(62, 40)
      ..lineTo(56, 220)
      ..lineTo(96, 220)
      ..lineTo(100, 96)
      ..lineTo(104, 220)
      ..lineTo(144, 220)
      ..lineTo(138, 40)
      ..close();
    _shape(canvas, legs, c);
    final band = RRect.fromRectAndRadius(const Rect.fromLTRB(60, 24, 140, 42), const Radius.circular(3));
    canvas.drawRRect(band, _fill(c));
    canvas.drawRRect(band, _line(_edge(c), 2.2));
    final stitch = _line(AppColors.gold.withValues(alpha: 0.9), 1.8);
    canvas.drawPath(
      Path()
        ..moveTo(100, 42)
        ..lineTo(100, 78)
        ..quadraticBezierTo(98, 86, 90, 86),
      stitch,
    );
    canvas.drawPath(Path()..moveTo(64, 50)..quadraticBezierTo(80, 52, 84, 66), stitch);
    canvas.drawPath(Path()..moveTo(136, 50)..quadraticBezierTo(120, 52, 116, 66), stitch);
    canvas.drawCircle(const Offset(100, 33), 2.8, _fill(AppColors.gold));
    final hem = _line(_shade(c), 2);
    canvas.drawLine(const Offset(57, 212), const Offset(95, 212), hem);
    canvas.drawLine(const Offset(105, 212), const Offset(143, 212), hem);
  }

  // ── the cards' own drawings ──────────────────────────────────────────────

  static void _hanger(Canvas canvas) {
    final metal = _line(_cream, 3);
    canvas.drawPath(
      Path()
        ..moveTo(92, 14)
        ..quadraticBezierTo(92, 4, 100, 4)
        ..quadraticBezierTo(108, 4, 108, 12)
        ..quadraticBezierTo(108, 18, 100, 22)
        ..lineTo(100, 28),
      metal,
    );
    canvas.drawPath(Path()..moveTo(100, 28)..lineTo(48, 52)..lineTo(152, 52)..close(), metal);
  }

  /// A tailor's dress form with a tape measure round the bust and a scan line at the waist.
  static void _bodyScan(Canvas canvas) {
    final form = Path()
      ..moveTo(90, 26)
      ..lineTo(110, 26)
      ..lineTo(110, 40)
      ..quadraticBezierTo(140, 42, 144, 56)
      ..quadraticBezierTo(140, 92, 128, 126)
      ..quadraticBezierTo(146, 156, 138, 186)
      ..lineTo(62, 186)
      ..quadraticBezierTo(54, 156, 72, 126)
      ..quadraticBezierTo(60, 92, 56, 56)
      ..quadraticBezierTo(60, 42, 90, 40)
      ..close();
    _shape(canvas, form, _cream);
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTRB(84, 18, 116, 28), const Radius.circular(4)),
        _fill(_edge(_cream)));
    canvas.drawRect(const Rect.fromLTRB(97, 186, 103, 222), _fill(AppColors.gold));
    canvas.drawOval(const Rect.fromLTRB(70, 218, 130, 230), _fill(AppColors.gold));
    // the tape measure: round the bust, its end hanging down
    final tape = Paint()
      ..color = AppColors.ink // the tape: pink would vanish on the pink stage
      ..style = PaintingStyle.stroke
      ..strokeWidth = 7
      ..strokeCap = StrokeCap.round;
    canvas.drawPath(Path()..moveTo(60, 82)..quadraticBezierTo(100, 96, 140, 82), tape);
    canvas.drawPath(Path()..moveTo(140, 82)..quadraticBezierTo(162, 104, 152, 146), tape);
    final tick = _line(Colors.white, 1.4);
    for (var i = 0; i < 9; i++) {
      final x = 66.0 + i * 9.5;
      final y = 84 + 10 * (1 - ((x - 100) / 40) * ((x - 100) / 40));
      canvas.drawLine(Offset(x, y - 2), Offset(x, y + 2), tick);
    }
    // the scan line
    final scan = Paint()
      ..color = AppColors.ink // light pink vanished on the logo-pink stage
      ..strokeWidth = 2.4;
    for (var x = 30.0; x < 170; x += 10) {
      canvas.drawLine(Offset(x, 140), Offset(x + 5, 140), scan);
    }
    canvas.drawCircle(const Offset(30, 140), 4, _fill(AppColors.ink));
    canvas.drawCircle(const Offset(170, 140), 4, _fill(AppColors.ink));
  }

  /// Head and shoulders with a bob haircut, and a comb.
  static void _hairstyle(Canvas canvas) {
    _shape(
      canvas,
      Path()
        ..moveTo(36, 240)
        ..quadraticBezierTo(40, 186, 100, 180)
        ..quadraticBezierTo(160, 186, 164, 240)
        ..close(),
      const Color(0xFFE9C9D6), // a soft rose top on the white stage (unslop, 1 Dec 2026)
    );
    canvas.drawRect(const Rect.fromLTRB(88, 140, 112, 186), _fill(_skin));
    // the bob, behind the face
    final back = Path()
      ..moveTo(52, 92)
      ..quadraticBezierTo(50, 30, 100, 28)
      ..quadraticBezierTo(150, 30, 148, 92)
      ..quadraticBezierTo(150, 140, 146, 150)
      ..quadraticBezierTo(126, 156, 120, 140)
      ..lineTo(80, 140)
      ..quadraticBezierTo(74, 156, 54, 150)
      ..quadraticBezierTo(50, 140, 52, 92)
      ..close();
    canvas.drawPath(back, _fill(_hair));
    canvas.drawOval(const Rect.fromLTRB(66, 48, 134, 148), _fill(_skin));
    // fringe
    canvas.drawPath(
      Path()
        ..moveTo(62, 84)
        ..quadraticBezierTo(64, 40, 100, 38)
        ..quadraticBezierTo(138, 40, 140, 84)
        ..quadraticBezierTo(122, 64, 104, 70)
        ..quadraticBezierTo(84, 60, 62, 84)
        ..close(),
      _fill(_hair),
    );
    canvas.drawPath(
      Path()..moveTo(78, 52)..quadraticBezierTo(96, 42, 118, 50),
      _line(const Color(0xFF5A403A), 2),
    );
    final eye = _fill(_ink);
    canvas.drawCircle(const Offset(86, 100), 3.4, eye);
    canvas.drawCircle(const Offset(114, 100), 3.4, eye);
    canvas.drawPath(Path()..moveTo(90, 124)..quadraticBezierTo(100, 131, 110, 124), _line(const Color(0xFFB0485F), 2.6));
    canvas.drawCircle(const Offset(78, 116), 5, _fill(AppColors.roseSoft.withValues(alpha: 0.35)));
    canvas.drawCircle(const Offset(122, 116), 5, _fill(AppColors.roseSoft.withValues(alpha: 0.35)));
    // a comb beside the hair
    canvas.save();
    canvas.translate(164, 70);
    canvas.rotate(0.5);
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTRB(-6, -30, 6, 30), const Radius.circular(3)),
        _fill(AppColors.gold));
    final teeth = _line(AppColors.gold, 2);
    for (var y = -26.0; y <= 26; y += 6) {
      canvas.drawLine(Offset(-6, y), Offset(-14, y), teeth);
    }
    canvas.restore();
  }
}
