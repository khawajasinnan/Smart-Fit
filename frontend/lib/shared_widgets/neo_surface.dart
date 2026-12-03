import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// The neo-brutalist block (30 Nov 2026, the user's reference picture): a solid fill, a thick ink
/// outline and a hard ink shadow down-right. When it can be tapped it presses INTO its shadow (moves
/// down-right while the shadow shrinks), the way neo-brutalist buttons feel.
class NeoSurface extends StatefulWidget {
  const NeoSurface({
    super.key,
    required this.child,
    this.color,
    this.borderRadius = AppRadius.lg,
    this.shadowOffset = 4,
    this.borderWidth = AppBorders.width,
    this.borderColor = AppColors.ink,
    this.shadowColor = AppColors.ink,
    this.padding,
    this.width,
    this.height,
    this.onTap,
    this.clip = true,
    this.alignment,
  });

  final Widget child;

  /// The fill; the theme's card colour when null.
  final Color? color;
  final double borderRadius;
  final double shadowOffset;
  final double borderWidth;
  final Color borderColor;
  final Color shadowColor;
  final EdgeInsetsGeometry? padding;
  final double? width;
  final double? height;
  final VoidCallback? onTap;

  /// Clip the child to the rounded box (images, colour blocks).
  final bool clip;
  final AlignmentGeometry? alignment;

  @override
  State<NeoSurface> createState() => _NeoSurfaceState();
}

class _NeoSurfaceState extends State<NeoSurface> {
  bool _down = false;

  void _set(bool v) {
    if (widget.onTap == null || _down == v) return;
    setState(() => _down = v);
  }

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(widget.borderRadius);
    final o = widget.shadowOffset;
    final shift = _down ? o : 0.0;
    final shadow = o - shift;
    Widget inner = widget.child;
    if (widget.padding != null) inner = Padding(padding: widget.padding!, child: inner);
    if (widget.clip) inner = ClipRRect(borderRadius: radius, child: inner);
    Widget box = AnimatedContainer(
      duration: context.reduceMotion ? Duration.zero : const Duration(milliseconds: 90),
      curve: Curves.easeOut,
      width: widget.width,
      height: widget.height,
      alignment: widget.alignment,
      transform: Matrix4.translationValues(shift, shift, 0),
      decoration: BoxDecoration(
        color: widget.color ?? context.sf.surfaceElevated,
        borderRadius: radius,
        border: Border.all(color: widget.borderColor, width: widget.borderWidth),
        boxShadow: shadow > 0
            ? [BoxShadow(color: widget.shadowColor, offset: Offset(shadow, shadow))]
            : const [],
      ),
      child: inner,
    );
    if (widget.onTap == null) return box;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTapDown: (_) => _set(true),
      onTapUp: (_) => _set(false),
      onTapCancel: () => _set(false),
      onTap: widget.onTap,
      child: box,
    );
  }
}
