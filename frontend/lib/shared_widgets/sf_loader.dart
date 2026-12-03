import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// SmartFit's loading indicator (2 Dec 2026, the user: "change the loading screen ... add another"): a
/// neo-brutalist tile in the accent colour (pink for women, purple for men) with an ink outline and hard
/// shadow, bouncing softly while a hanger swings in it, and three neon-green dots pulsing in turn below.
///
/// Below [_logoMinSize] (inside buttons, list rows) it is just the ring. Honours "remove animations"
/// (everything stays still).
class SFLoader extends StatefulWidget {
  const SFLoader({super.key, this.size = 72, this.label, this.color});

  /// Small ring for buttons and inline rows.
  const SFLoader.small({super.key, this.color}) : size = 20, label = null;

  final double size;

  /// Optional caption under the loader, e.g. "Analyzing your photo…".
  final String? label;

  /// Single ring colour (e.g. white on a filled button); default is the brand gradient.
  final Color? color;

  static const double _logoMinSize = 40;

  @override
  State<SFLoader> createState() => _SFLoaderState();
}

class _SFLoaderState extends State<SFLoader> with SingleTickerProviderStateMixin {
  late final AnimationController _spin = AnimationController(vsync: this, duration: const Duration(milliseconds: 1400));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.of(context).disableAnimations) {
      _spin.stop();
    } else if (!_spin.isAnimating) {
      _spin.repeat();
    }
  }

  @override
  void dispose() {
    _spin.dispose();
    super.dispose();
  }

  Widget _ring(double size) {
    final stroke = math.max(2.0, size * 0.12);
    return SizedBox.square(
      dimension: size,
      child: AnimatedBuilder(
        animation: _spin,
        builder: (context, _) => CustomPaint(
          size: Size.square(size),
          painter: _RingPainter(
            progress: _spin.value,
            stroke: stroke,
            track: (widget.color ?? context.sf.ink).withValues(alpha: 0.10),
            color: widget.color,
            from: context.sf.highlight,
          ),
        ),
      ),
    );
  }

  Widget _tile(double size) {
    final shadow = math.max(3.0, size * 0.07);
    return SizedBox(
      width: size + shadow,
      height: size * 1.32,
      child: AnimatedBuilder(
        animation: _spin,
        builder: (context, _) {
          final t = _spin.value;
          final bounce = math.sin(t * math.pi * 2).abs(); // up twice a cycle
          final swing = math.sin(t * math.pi * 2) * 0.28; // the hanger's pendulum, radians
          return Column(
            children: [
              Transform.translate(
                offset: Offset(0, -bounce * size * 0.06),
                child: Container(
                  width: size,
                  height: size,
                  decoration: BoxDecoration(
                    color: widget.color ?? AppColors.rose,
                    borderRadius: BorderRadius.circular(size * 0.24),
                    border: Border.all(color: AppColors.ink, width: math.max(2.0, size * 0.035)),
                    boxShadow: [BoxShadow(color: AppColors.ink, offset: Offset(shadow, shadow * (1 - bounce * 0.5)))],
                  ),
                  child: Transform.rotate(
                    angle: swing,
                    alignment: const Alignment(0, -0.62), // swings from its hook
                    child: CustomPaint(painter: _HangerPainter(stroke: math.max(2.0, size * 0.05))),
                  ),
                ),
              ),
              const Spacer(),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  for (var i = 0; i < 3; i++) ...[
                    if (i > 0) SizedBox(width: size * 0.08),
                    _Dot(size: size * 0.13, lit: _pulse(t, i)),
                  ],
                ],
              ),
            ],
          );
        },
      ),
    );
  }

  /// 0..1: how lit dot [i] is now (each in turn).
  static double _pulse(double t, int i) {
    final x = (t * 3 - i) % 3;
    return x < 1 ? math.sin(x * math.pi) : 0;
  }

  @override
  Widget build(BuildContext context) {
    final size = widget.size;
    final shape = size >= SFLoader._logoMinSize ? _tile(size) : _ring(size);
    return Semantics(
      label: widget.label ?? 'Loading',
      child: widget.label == null
          ? shape
          : Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                shape,
                const SizedBox(height: 14),
                Text(
                  widget.label!,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: context.sf.textMuted),
                ),
              ],
            ),
    );
  }
}

/// One of the loader's dots: neon green when lit, ink outlined.
class _Dot extends StatelessWidget {
  const _Dot({required this.size, required this.lit});

  final double size;
  final double lit;

  @override
  Widget build(BuildContext context) {
    return Transform.translate(
      offset: Offset(0, -lit * size * 0.5),
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: Color.lerp(context.sf.surfaceElevated, AppColors.neonGreen, lit),
          border: Border.all(color: AppColors.ink, width: math.max(1.5, size * 0.16)),
        ),
      ),
    );
  }
}

/// A clothes hanger in ink: the hook, the shoulders and the bar.
class _HangerPainter extends CustomPainter {
  _HangerPainter({required this.stroke});

  final double stroke;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width, h = size.height;
    final p = Paint()
      ..color = AppColors.ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final hook = Path()
      ..moveTo(w * 0.5, h * 0.42)
      ..lineTo(w * 0.5, h * 0.34)
      ..arcToPoint(Offset(w * 0.42, h * 0.24), radius: Radius.circular(w * 0.07), clockwise: false)
      ..arcToPoint(Offset(w * 0.58, h * 0.24), radius: Radius.circular(w * 0.08));
    canvas.drawPath(hook, p);
    final body = Path()
      ..moveTo(w * 0.5, h * 0.42)
      ..lineTo(w * 0.18, h * 0.66)
      ..quadraticBezierTo(w * 0.14, h * 0.71, w * 0.21, h * 0.72)
      ..lineTo(w * 0.79, h * 0.72)
      ..quadraticBezierTo(w * 0.86, h * 0.71, w * 0.82, h * 0.66)
      ..close();
    canvas.drawPath(body, p);
  }

  @override
  bool shouldRepaint(_HangerPainter old) => old.stroke != stroke;
}

class _RingPainter extends CustomPainter {
  _RingPainter({required this.progress, required this.stroke, required this.track, this.color, Color? from}) : from = from ?? AppColors.rose;

  final double progress;
  final double stroke;
  final Color track;
  final Color? color;

  /// The arc's first colour (violet on light, lime on dark), then pink.
  final Color from;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = (Offset.zero & size).deflate(stroke / 2);
    canvas.drawArc(rect, 0, math.pi * 2, false, Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..color = track);

    // The arc breathes between ~25% and ~75% of the circle while it turns.
    final sweep = math.pi * (0.5 + 1.0 * (0.5 - 0.5 * math.cos(progress * math.pi * 2)));
    final start = progress * math.pi * 2 * 1.5 - math.pi / 2;
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round;
    if (color != null) {
      paint.color = color!;
    } else {
      paint.shader = SweepGradient(
        startAngle: 0,
        endAngle: sweep,
        colors: [from, AppColors.rose],
        transform: GradientRotation(start),
      ).createShader(rect);
    }
    canvas.drawArc(rect, start, sweep, false, paint);
  }

  @override
  bool shouldRepaint(_RingPainter old) =>
      old.progress != progress || old.stroke != stroke || old.track != track || old.color != color || old.from != from;
}

/// The loader's turning 3D kurta: 24 pre-rendered frames.
class ClothFrames {
  ClothFrames._();

  static const count = 24;
  static String path(int i) => 'assets/loader/cloth_${i.toString().padLeft(2, '0')}.png';

  static bool _precached = false;

  /// Decode every frame once up front so the first spin doesn't flicker.
  static void precache(BuildContext context) {
    if (_precached) return;
    _precached = true;
    for (var i = 0; i < count; i++) {
      precacheImage(AssetImage(path(i)), context).catchError((Object _) {});
    }
  }

  static Widget frame(int i, {required double size}) => Image.asset(
        path(i),
        width: size,
        height: size,
        gaplessPlayback: true, // no blank between frames
        filterQuality: FilterQuality.medium,
        excludeFromSemantics: true,
        errorBuilder: (_, _, _) => SizedBox.square(dimension: size),
      );
}
