import 'package:flutter/material.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// SmartFit's signature detail (1 Dec 2026, unslop direction "a tailor's fitting room"): a tailor's
/// measuring tape as a rule, small ticks every 6 px and a taller one every fifth. Used under section
/// titles where sizes and products are, and nowhere else. Decorative: excluded from accessibility.
class TapeRule extends StatelessWidget {
  const TapeRule({super.key, this.height = 8});

  final double height;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
        child: SizedBox(
          height: height,
          width: double.infinity,
          child: CustomPaint(painter: _TapePainter(context.sf.ink.withValues(alpha: 0.35))),
        ),
      );
}

class _TapePainter extends CustomPainter {
  _TapePainter(this.colour);

  final Color colour;
  static const double step = 6;

  @override
  void paint(Canvas canvas, Size size) {
    final p = Paint()
      ..color = colour
      ..strokeWidth = 1.2;
    canvas.drawLine(Offset(0, 0.6), Offset(size.width, 0.6), p);
    var i = 0;
    for (var x = 0.6; x <= size.width; x += step, i++) {
      final long = i % 5 == 0;
      canvas.drawLine(Offset(x, 0), Offset(x, long ? size.height : size.height * 0.45), p);
    }
  }

  @override
  bool shouldRepaint(_TapePainter old) => old.colour != colour;
}
