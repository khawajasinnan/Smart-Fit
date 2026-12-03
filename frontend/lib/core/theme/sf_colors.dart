import 'dart:ui' show lerpDouble;

import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/app_tokens.dart';

/// SmartFit-specific theme colours that Material's ColorScheme doesn't cover:
/// brand gradients, glass surfaces, ambient orbs, the clothing pattern tint,
/// skeleton shimmer and the floating nav bar. Has a light and a dark variant.
@immutable
class SFColors extends ThemeExtension<SFColors> {
  const SFColors({
    required this.brandGradient,
    required this.heroGradient,
    required this.ink,
    required this.textMuted,
    required this.surfaceElevated,
    required this.surfaceSunken,
    required this.divider,
    required this.glassFill,
    required this.glassBorder,
    required this.cardShadow,
    required this.orbA,
    required this.orbB,
    required this.orbC,
    required this.patternTint,
    required this.patternOpacity,
    required this.shimmerBase,
    required this.shimmerHighlight,
    required this.navFill,
    required this.navBorder,
    required this.accentText,
    required this.success,
    required this.warning,
    required this.info,
    required this.highlight,
    this.onBrand = AppColors.ink, // ink on the logo pink (1 Dec 2026; white was for the purple)
  });

  /// The rose brand fill (CTAs, badges, avatar ring, user chat bubbles).
  /// Flat: both stops are the same colour. Text/icons on it use [onBrand].
  final LinearGradient brandGradient;

  /// The brand fill as one colour.
  Color get brand => brandGradient.colors.first;

  /// Text and icons drawn on [brandGradient] (white on rose in both themes).
  final Color onBrand;

  /// Dark scrim over editorial photos so white text stays readable.
  final LinearGradient heroGradient;

  final Color ink;
  final Color textMuted;
  final Color surfaceElevated;
  final Color surfaceSunken;
  final Color divider;
  final Color glassFill;
  final Color glassBorder;
  final List<BoxShadow> cardShadow;
  final Color orbA;
  final Color orbB;
  final Color orbC;
  final Color patternTint;
  final double patternOpacity;
  final Color shimmerBase;
  final Color shimmerHighlight;
  final Color navFill;
  final Color navBorder;

  /// The pink accent, readable as text on this theme's surfaces (section labels).
  final Color accentText;
  final Color success;
  final Color warning;
  final Color info;

  /// Small accents (section labels, selected states, outlines, focus):
  /// deep rose on light, soft rose on dark.
  final Color highlight;

  /// Neo-brutalism (30 Nov 2026): solid cream cards with ink borders and hard ink shadows on the cream
  /// grid page; no glows, no blur.
  /// One instance per accent (pink / violet: AppColors.useAccentFor), so a theme switch can tell it apart.
  static SFColors get light => (_light ??= {})[AppColors.menAccent] ??= _buildLight();
  static SFColors get dark => (_dark ??= {})[AppColors.menAccent] ??= _buildDark();
  static Map<bool, SFColors>? _light, _dark;

  static SFColors _buildLight() => SFColors(
    brandGradient: AppColors.primaryGradient,
    heroGradient: LinearGradient(
      begin: Alignment.topCenter,
      end: Alignment.bottomCenter,
      colors: [Color(0x0017131F), Color(0x4017131F), Color(0xE017131F)],
      stops: [0.35, 0.6, 1],
    ),
    ink: AppColors.ink900,
    textMuted: AppColors.ink400,
    surfaceElevated: AppColors.surface1,
    surfaceSunken: Color(0xFFF3E7D9),
    divider: AppColors.ink,
    glassFill: AppColors.surface1, // solid cards (the old frosted glass)
    glassBorder: AppColors.ink,
    cardShadow: AppShadows.md,
    orbA: Color(0x00000000), // no glows in neo-brutalism
    orbB: Color(0x00000000),
    orbC: Color(0x00000000),
    patternTint: AppColors.pink, // the clothing icons behind content, hot pink
    patternOpacity: 0.10,
    shimmerBase: Color(0xFFE3ECD3),
    shimmerHighlight: Color(0xFFFFF8F0),
    navFill: AppColors.surface1,
    navBorder: AppColors.ink,
    accentText: AppColors.roseText, // deep pink: readable text (the logo pink is a fill)
    success: Color(0xFF15803D),
    warning: Color(0xFFB45309),
    info: Color(0xFF2563EB),
    highlight: AppColors.roseText,
  );

  /// Charcoal page, the same ink borders and hard shadows, cream text.
  static SFColors _buildDark() => SFColors(
    brandGradient: AppColors.primaryGradientDark,
    heroGradient: LinearGradient(
      begin: Alignment.topCenter,
      end: Alignment.bottomCenter,
      colors: [Color(0x00000000), Color(0x66000000), Color(0xF2000000)],
      stops: [0.3, 0.6, 1],
    ),
    ink: AppColors.darkInk,
    textMuted: AppColors.darkMuted,
    surfaceElevated: AppColors.darkSurface1,
    surfaceSunken: Color(0xFF1A171F),
    divider: AppColors.ink,
    glassFill: AppColors.darkSurface1,
    glassBorder: AppColors.ink,
    cardShadow: AppShadows.md,
    orbA: Color(0x00000000),
    orbB: Color(0x00000000),
    orbC: Color(0x00000000),
    patternTint: AppColors.pink,
    patternOpacity: 0.08,
    shimmerBase: Color(0xFF2E2934),
    shimmerHighlight: Color(0xFF3A3441),
    navFill: AppColors.darkSurface1,
    navBorder: AppColors.ink,
    accentText: AppColors.roseSoft,
    success: AppColors.successDark,
    warning: AppColors.warningDark,
    info: Color(0xFF7AB8F0),
    highlight: AppColors.roseSoft,
  );

  @override
  SFColors copyWith({
    LinearGradient? brandGradient,
    LinearGradient? heroGradient,
    Color? ink,
    Color? textMuted,
    Color? surfaceElevated,
    Color? surfaceSunken,
    Color? divider,
    Color? glassFill,
    Color? glassBorder,
    List<BoxShadow>? cardShadow,
    Color? orbA,
    Color? orbB,
    Color? orbC,
    Color? patternTint,
    double? patternOpacity,
    Color? shimmerBase,
    Color? shimmerHighlight,
    Color? navFill,
    Color? navBorder,
    Color? accentText,
    Color? success,
    Color? warning,
    Color? info,
    Color? highlight,
    Color? onBrand,
  }) {
    return SFColors(
      brandGradient: brandGradient ?? this.brandGradient,
      heroGradient: heroGradient ?? this.heroGradient,
      ink: ink ?? this.ink,
      textMuted: textMuted ?? this.textMuted,
      surfaceElevated: surfaceElevated ?? this.surfaceElevated,
      surfaceSunken: surfaceSunken ?? this.surfaceSunken,
      divider: divider ?? this.divider,
      glassFill: glassFill ?? this.glassFill,
      glassBorder: glassBorder ?? this.glassBorder,
      cardShadow: cardShadow ?? this.cardShadow,
      orbA: orbA ?? this.orbA,
      orbB: orbB ?? this.orbB,
      orbC: orbC ?? this.orbC,
      patternTint: patternTint ?? this.patternTint,
      patternOpacity: patternOpacity ?? this.patternOpacity,
      shimmerBase: shimmerBase ?? this.shimmerBase,
      shimmerHighlight: shimmerHighlight ?? this.shimmerHighlight,
      navFill: navFill ?? this.navFill,
      navBorder: navBorder ?? this.navBorder,
      accentText: accentText ?? this.accentText,
      success: success ?? this.success,
      warning: warning ?? this.warning,
      info: info ?? this.info,
      highlight: highlight ?? this.highlight,
      onBrand: onBrand ?? this.onBrand,
    );
  }

  @override
  SFColors lerp(ThemeExtension<SFColors>? other, double t) {
    if (other is! SFColors) return this;
    Color c(Color a, Color b) => Color.lerp(a, b, t)!;
    return SFColors(
      brandGradient: LinearGradient.lerp(brandGradient, other.brandGradient, t)!,
      heroGradient: LinearGradient.lerp(heroGradient, other.heroGradient, t)!,
      ink: c(ink, other.ink),
      textMuted: c(textMuted, other.textMuted),
      surfaceElevated: c(surfaceElevated, other.surfaceElevated),
      surfaceSunken: c(surfaceSunken, other.surfaceSunken),
      divider: c(divider, other.divider),
      glassFill: c(glassFill, other.glassFill),
      glassBorder: c(glassBorder, other.glassBorder),
      cardShadow: BoxShadow.lerpList(cardShadow, other.cardShadow, t) ?? other.cardShadow,
      orbA: c(orbA, other.orbA),
      orbB: c(orbB, other.orbB),
      orbC: c(orbC, other.orbC),
      patternTint: c(patternTint, other.patternTint),
      patternOpacity: lerpDouble(patternOpacity, other.patternOpacity, t)!,
      shimmerBase: c(shimmerBase, other.shimmerBase),
      shimmerHighlight: c(shimmerHighlight, other.shimmerHighlight),
      navFill: c(navFill, other.navFill),
      navBorder: c(navBorder, other.navBorder),
      accentText: c(accentText, other.accentText),
      success: c(success, other.success),
      warning: c(warning, other.warning),
      info: c(info, other.info),
      highlight: c(highlight, other.highlight),
      onBrand: c(onBrand, other.onBrand),
    );
  }
}

/// Short-hands: `context.sf`, `context.cs`, `context.tt`, `context.reduceMotion`.
extension SFThemeContext on BuildContext {
  SFColors get sf => Theme.of(this).extension<SFColors>() ?? SFColors.light;
  ColorScheme get cs => Theme.of(this).colorScheme;
  TextTheme get tt => Theme.of(this).textTheme;
  bool get isDark => Theme.of(this).brightness == Brightness.dark;

  /// True when the OS asks for reduced motion — ambient/looping animation
  /// must stop (design.md §8).
  bool get reduceMotion => MediaQuery.maybeDisableAnimationsOf(this) ?? false;
}
