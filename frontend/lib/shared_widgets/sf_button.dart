import 'package:flutter/material.dart';
import 'package:smartfit/shared_widgets/sf_loader.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/shared_widgets/pressable.dart';

/// SmartFit button (design.md §6).
/// * primary — signature violet->pink gradient pill with a soft glow
/// * secondary — quiet neutral surface pill
/// * outline — transparent, outlined in the primary colour
/// * danger — destructive actions
/// * glass — translucent, for use over photos
enum SFButtonVariant { primary, secondary, outline, danger, glass }

class SFButton extends StatelessWidget {
  const SFButton({
    super.key,
    required this.label,
    this.onPressed,
    this.variant = SFButtonVariant.primary,
    this.isLoading = false,
    this.icon,
    this.trailingIcon,
    this.width,
    this.height = 56,
    this.showGlow = true,
  });

  final String label;
  final VoidCallback? onPressed;
  final SFButtonVariant variant;
  final bool isLoading;
  final IconData? icon;
  final IconData? trailingIcon;
  final double? width;
  final double height;
  final bool showGlow;

  bool get _enabled => onPressed != null && !isLoading;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final cs = context.cs;
    final fg = switch (variant) {
      SFButtonVariant.primary => sf.onBrand,
      SFButtonVariant.glass => Colors.white,
      SFButtonVariant.outline => sf.ink,
      SFButtonVariant.secondary => AppColors.ink,
      SFButtonVariant.danger => cs.onErrorContainer,
    };

    // Neo-brutalism (30 Nov 2026, the user's reference "Next" button): flat fills, a thick ink outline
    // and a hard ink shadow; pressing pushes the button into its shadow (Pressable).
    final shadow = _enabled ? AppShadows.md : const <BoxShadow>[];
    final ink = Border.all(color: AppColors.ink, width: AppBorders.width);
    final decoration = switch (variant) {
      SFButtonVariant.primary => BoxDecoration(
          color: sf.brand,
          borderRadius: AppRadius.mdAll,
          border: ink,
          boxShadow: showGlow ? shadow : null,
        ),
      SFButtonVariant.outline => BoxDecoration(
          color: sf.surfaceElevated,
          borderRadius: AppRadius.mdAll,
          border: ink,
          boxShadow: shadow,
        ),
      SFButtonVariant.secondary => BoxDecoration(
          color: AppColors.lime,
          borderRadius: AppRadius.mdAll,
          border: ink,
          boxShadow: shadow,
        ),
      SFButtonVariant.danger => BoxDecoration(
          color: cs.errorContainer,
          borderRadius: AppRadius.mdAll,
          border: ink,
          boxShadow: shadow,
        ),
      SFButtonVariant.glass => BoxDecoration(
          color: Colors.white.withValues(alpha: 0.18),
          borderRadius: AppRadius.mdAll,
          border: Border.all(color: Colors.white.withValues(alpha: 0.7), width: AppBorders.thin),
        ),
    };

    final labelStyle = context.tt.labelLarge?.copyWith(color: fg, fontSize: 16, fontWeight: FontWeight.w700);
    final content = isLoading
        ? SizedBox(
            width: 22,
            height: 22,
            child: SFLoader.small(color: fg),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (icon != null) ...[Icon(icon, size: 20, color: fg), const SizedBox(width: 8)],
              Flexible(child: Text(label, style: labelStyle, maxLines: 1, overflow: TextOverflow.ellipsis)),
              if (trailingIcon != null) ...[const SizedBox(width: 8), Icon(trailingIcon, size: 20, color: fg)],
            ],
          );

    return Semantics(
      // its own node: without it the label merged into the surrounding card (found by the E2E run,
      // 20 Nov 2026: "Ayesha Test, email, Edit profile" was one button to a screen reader)
      container: true,
      button: true,
      enabled: _enabled,
      label: isLoading ? '$label, loading' : label,
      excludeSemantics: true,
      child: Opacity(
        opacity: onPressed == null && !isLoading ? 0.5 : 1,
        child: Pressable(
          onTap: _enabled ? onPressed : null,
          child: AnimatedContainer(
            duration: AppDurations.base,
            width: width ?? double.infinity,
            height: height,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            decoration: decoration,
            alignment: Alignment.center,
            child: AnimatedSwitcher(duration: AppDurations.fast, child: KeyedSubtree(key: ValueKey(isLoading), child: content)),
          ),
        ),
      ),
    );
  }
}
