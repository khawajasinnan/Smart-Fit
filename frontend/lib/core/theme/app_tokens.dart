import 'package:flutter/animation.dart';
import 'package:flutter/painting.dart';
import 'package:smartfit/core/constants/app_colors.dart';

/// Spacing scale — 4 px grid (design.md §4).
abstract final class AppSpace {
  static const double xxs = 4;
  static const double xs = 8;
  static const double sm = 12;
  static const double md = 16;
  static const double lg = 20;
  static const double xl = 24;
  static const double xxl = 32;
  static const double xxxl = 40;
  static const double huge = 48;
  static const double giant = 64;

  /// Side gutter of every screen.
  static const double gutter = 20;
}

/// Corner radii — neo-brutalism (30 Nov 2026): small, firm corners like the reference picture.
abstract final class AppRadius {
  static const double sm = 8;
  static const double md = 12;
  static const double lg = 14;
  static const double xl = 18;
  static const double pill = 999;

  static const BorderRadius smAll = BorderRadius.all(Radius.circular(sm));
  static const BorderRadius mdAll = BorderRadius.all(Radius.circular(md));
  static const BorderRadius lgAll = BorderRadius.all(Radius.circular(lg));
  static const BorderRadius xlAll = BorderRadius.all(Radius.circular(xl));
  static const BorderRadius pillAll = BorderRadius.all(Radius.circular(pill));
}

/// Motion durations (design.md §5.1).
abstract final class AppDurations {
  static const Duration instant = Duration(milliseconds: 100);
  static const Duration fast = Duration(milliseconds: 150);
  static const Duration base = Duration(milliseconds: 250);
  static const Duration slow = Duration(milliseconds: 400);
  static const Duration entrance = Duration(milliseconds: 550);
  static const Duration ambient = Duration(seconds: 9);
}

/// Motion curves (design.md §5.1).
abstract final class AppCurves {
  static const Curve enter = Curves.easeOutCubic;
  static const Curve move = Curves.easeInOutCubic;
  static const Curve playful = Curves.easeOutBack;
}

/// Neo-brutalist elevation (30 Nov 2026): hard ink shadows, no blur, offset down-right, with the thick
/// ink borders of [AppBorders]. On the dark theme the charcoal page keeps the ink shadow visible.
abstract final class AppShadows {
  static List<BoxShadow> hard([double offset = 4, Color color = AppColors.ink]) =>
      [BoxShadow(color: color, offset: Offset(offset, offset))];

  static const List<BoxShadow> sm = [BoxShadow(color: AppColors.ink, offset: Offset(3, 3))];
  static const List<BoxShadow> md = [BoxShadow(color: AppColors.ink, offset: Offset(4, 4))];
  static const List<BoxShadow> lg = [BoxShadow(color: AppColors.ink, offset: Offset(6, 6))];

  /// Formerly a coloured glow; neo-brutalism uses the hard ink shadow instead.
  static List<BoxShadow> glow(Color color, {double opacity = 0.35}) => md;

  static const List<BoxShadow> darkMd = md;

  static final List<BoxShadow> brandGlow = md;
}

/// The ink outline every neo-brutalist surface has.
abstract final class AppBorders {
  static const double width = 2.5;
  static const double thin = 1.8;
  static Border all([Color color = AppColors.ink, double w = width]) => Border.all(color: color, width: w);
  static BorderSide side([Color color = AppColors.ink, double w = width]) => BorderSide(color: color, width: w);
}
