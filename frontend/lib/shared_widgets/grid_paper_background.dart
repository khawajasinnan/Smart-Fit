import 'package:flutter/material.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// The neo-brutalist page (30 Nov 2026, the user's reference picture): cream paper with a faint square
/// grid (charcoal with a faint light grid on the dark theme). Static, cheap to paint.
class GridPaperBackground extends StatelessWidget {
  const GridPaperBackground({super.key, this.cell = 28});

  /// Grid square size in logical pixels.
  final double cell;

  @override
  Widget build(BuildContext context) {
    final line = context.isDark ? const Color(0x14FCF3EA) : const Color(0x1417131F);
    return IgnorePointer(
      child: RepaintBoundary(
        child: CustomPaint(painter: _GridPainter(cell: cell, color: line), size: Size.infinite),
      ),
    );
  }
}

class _GridPainter extends CustomPainter {
  _GridPainter({required this.cell, required this.color});

  final double cell;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = 1;
    for (var x = 0.0; x <= size.width; x += cell) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), paint);
    }
    for (var y = 0.0; y <= size.height; y += cell) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
    }
  }

  @override
  bool shouldRepaint(_GridPainter old) => old.cell != cell || old.color != color;
}
