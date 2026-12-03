import 'package:animations/animations.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// SmartFit themes, "Neo-brutalism" (30 Nov 2026, the user's reference picture): light (cream grid
/// paper, solid cards with thick ink borders and hard ink shadows, purple buttons with white text, hot
/// pink and lime blocks) and dark (charcoal page, the same ink borders and shadows, cream text), built
/// from the same recipe.
class AppTheme {
  AppTheme._();

  // Kept for existing widgets; new code uses AppRadius.
  static const double radiusSm = AppRadius.sm;
  static const double radiusMd = AppRadius.md;
  static const double radiusLg = AppRadius.lg;
  static const double radiusXl = AppRadius.lg;
  static const double radiusXxl = AppRadius.xl;
  static const double radiusFull = AppRadius.pill;

  static ThemeData get lightTheme => _build(
    brightness: Brightness.light,
    scheme: ColorScheme(
      brightness: Brightness.light,
      primary: AppColors.rose,
      onPrimary: AppColors.onPrimary,
      primaryContainer: AppColors.blush,
      onPrimaryContainer: AppColors.roseDeep,
      secondary: AppColors.rose,
      onSecondary: AppColors.onSecondary,
      secondaryContainer: AppColors.blush,
      onSecondaryContainer: AppColors.roseDeep,
      tertiary: AppColors.tertiary,
      onTertiary: Colors.white,
      error: AppColors.error,
      onError: Colors.white,
      errorContainer: AppColors.errorContainer,
      onErrorContainer: AppColors.onErrorContainer,
      surface: AppColors.surface0,
      onSurface: AppColors.ink900,
      onSurfaceVariant: AppColors.ink700,
      surfaceContainerLowest: AppColors.surface1,
      surfaceContainerLow: AppColors.surfaceContainerLow,
      surfaceContainer: AppColors.surfaceContainer,
      surfaceContainerHigh: AppColors.surfaceContainerHigh,
      surfaceContainerHighest: AppColors.surfaceContainerHighest,
      outline: AppColors.outline,
      outlineVariant: AppColors.border,
      inverseSurface: AppColors.inverseSurface,
      onInverseSurface: AppColors.inverseOnSurface,
      inversePrimary: AppColors.roseSoft,
      surfaceTint: Colors.transparent,
      shadow: Colors.black,
      scrim: Colors.black,
    ),
    sf: SFColors.light,
  );

  /// Charcoal with the logo pink: light pink for text and links, the logo pink fill for buttons.
  static ThemeData get darkTheme => _build(
    brightness: Brightness.dark,
    scheme: ColorScheme(
      brightness: Brightness.dark,
      primary: AppColors.roseSoft,
      onPrimary: AppColors.ink,
      primaryContainer: AppColors.blushDark,
      onPrimaryContainer: Color(0xFFFFD6EA),
      secondary: AppColors.roseSoft,
      onSecondary: AppColors.ink,
      secondaryContainer: AppColors.blushDark,
      onSecondaryContainer: Color(0xFFFFD6EA),
      tertiary: AppColors.gold,
      onTertiary: Colors.black,
      error: AppColors.darkError,
      onError: AppColors.ink900,
      errorContainer: AppColors.darkErrorContainer,
      onErrorContainer: Color(0xFFFFDAD6),
      surface: AppColors.darkSurface0,
      onSurface: AppColors.darkInk,
      onSurfaceVariant: AppColors.darkMuted,
      surfaceContainerLowest: AppColors.darkBg,
      surfaceContainerLow: Color(0xFF141016),
      surfaceContainer: AppColors.darkSurface1,
      surfaceContainerHigh: AppColors.darkSurface2,
      surfaceContainerHighest: Color(0xFF2E2630),
      outline: Color(0xFF6B5F69),
      outlineVariant: AppColors.darkBorder,
      inverseSurface: AppColors.darkInk,
      onInverseSurface: AppColors.ink900,
      inversePrimary: AppColors.rose,
      surfaceTint: Colors.transparent,
      shadow: Colors.black,
      scrim: Colors.black,
    ),
    sf: SFColors.dark,
  );

  /// Space Grotesk (heavy) for headings and text; Space Mono for the small labels.
  static TextTheme _textTheme(Color ink, Color muted) {
    const editorial = AppTextStyles.headlineFont;
    const body = AppTextStyles.bodyFont;
    const mono = AppTextStyles.monoFont;
    return TextTheme(
      displayLarge: TextStyle(
        fontFamily: editorial,
        fontSize: 48,
        height: 1.05,
        fontWeight: FontWeight.w700,
        letterSpacing: -1.4,
        color: ink,
      ),
      displayMedium: TextStyle(
        fontFamily: editorial,
        fontSize: 40,
        height: 1.1,
        fontWeight: FontWeight.w700,
        letterSpacing: -1.0,
        color: ink,
      ),
      displaySmall: TextStyle(
        fontFamily: editorial,
        fontSize: 32,
        height: 1.15,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.6,
        color: ink,
      ),
      headlineLarge: TextStyle(
        fontFamily: editorial,
        fontSize: 28,
        height: 1.2,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.4,
        color: ink,
      ),
      headlineMedium: TextStyle(
        fontFamily: editorial,
        fontSize: 24,
        height: 1.25,
        fontWeight: FontWeight.w700,
        letterSpacing: -0.2,
        color: ink,
      ),
      headlineSmall: TextStyle(
        fontFamily: editorial,
        fontSize: 20,
        height: 1.3,
        fontWeight: FontWeight.w700,
        color: ink,
      ),
      titleLarge: TextStyle(
        fontFamily: body,
        fontSize: 18,
        height: 1.35,
        fontWeight: FontWeight.w600,
        color: ink,
      ),
      titleMedium: TextStyle(
        fontFamily: body,
        fontSize: 16,
        height: 1.4,
        fontWeight: FontWeight.w600,
        color: ink,
      ),
      titleSmall: TextStyle(
        fontFamily: body,
        fontSize: 14,
        height: 1.4,
        fontWeight: FontWeight.w600,
        color: ink,
      ),
      bodyLarge: TextStyle(
        fontFamily: body,
        fontSize: 16,
        height: 1.5,
        fontWeight: FontWeight.w400,
        color: ink,
      ),
      bodyMedium: TextStyle(
        fontFamily: body,
        fontSize: 14,
        height: 1.45,
        fontWeight: FontWeight.w400,
        color: muted,
      ),
      bodySmall: TextStyle(
        fontFamily: body,
        fontSize: 12,
        height: 1.35,
        fontWeight: FontWeight.w400,
        color: muted,
      ),
      labelLarge: TextStyle(
        fontFamily: body,
        fontSize: 15,
        height: 1.2,
        fontWeight: FontWeight.w600,
        letterSpacing: 0.1,
        color: ink,
      ),
      labelMedium: TextStyle(
        fontFamily: mono,
        fontSize: 13,
        height: 1.2,
        fontWeight: FontWeight.w600,
        letterSpacing: 0.5,
        color: muted,
      ),
      labelSmall: TextStyle(
        fontFamily: mono,
        fontSize: 11,
        height: 1.2,
        fontWeight: FontWeight.w600,
        letterSpacing: 0,
        color: muted,
      ),
    );
  }

  static ThemeData _build({
    required Brightness brightness,
    required ColorScheme scheme,
    required SFColors sf,
  }) {
    final isDark = brightness == Brightness.dark;
    final text = _textTheme(sf.ink, scheme.onSurfaceVariant);
    final fieldFill = isDark ? AppColors.darkSurface1 : AppColors.surface1;
    // Selected / active controls: the logo pink with INK marks, in both themes (1 Dec 2026).
    final selectFill = isDark ? AppColors.roseBright : AppColors.rose;
    const onSelect = AppColors.ink;
    final buttonFill = selectFill;
    // neo-brutalism: every control has a thick ink outline
    const inkSide = BorderSide(color: AppColors.ink, width: AppBorders.width);
    const boxShape = RoundedRectangleBorder(borderRadius: AppRadius.mdAll, side: inkSide);
    OutlineInputBorder border(Color c, [double w = AppBorders.thin]) => OutlineInputBorder(
      borderRadius: AppRadius.mdAll,
      borderSide: BorderSide(color: c, width: w),
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      scaffoldBackgroundColor: isDark ? AppColors.darkBg : AppColors.surface0,
      canvasColor: isDark ? AppColors.darkBg : AppColors.surface0,
      fontFamily: AppTextStyles.bodyFont,
      textTheme: text,
      extensions: [sf],
      splashFactory: InkRipple.splashFactory,
      dividerTheme: DividerThemeData(color: sf.divider, thickness: 1.5, space: 1.5),
      iconTheme: IconThemeData(color: sf.ink),

      appBarTheme: AppBarTheme(
        centerTitle: true,
        elevation: 0,
        scrolledUnderElevation: 0,
        backgroundColor: Colors.transparent,
        foregroundColor: sf.ink,
        titleTextStyle: text.titleLarge,
        systemOverlayStyle: isDark
            ? SystemUiOverlayStyle.light
            : SystemUiOverlayStyle.dark,
      ),

      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: buttonFill,
          foregroundColor: onSelect,
          elevation: 0,
          minimumSize: const Size(64, 56),
          padding: const EdgeInsets.symmetric(horizontal: 28, vertical: 16),
          shape: boxShape,
          textStyle: text.labelLarge,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: buttonFill,
          foregroundColor: onSelect,
          minimumSize: const Size(64, 52),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          shape: boxShape,
          textStyle: text.labelLarge,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: sf.ink,
          backgroundColor: sf.surfaceElevated,
          minimumSize: const Size(64, 52),
          side: inkSide,
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          shape: boxShape,
          textStyle: text.labelLarge,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: scheme.primary,
          textStyle: text.labelLarge,
          minimumSize: const Size(44, 44),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        ),
      ),

      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: fieldFill,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 18,
          vertical: 18,
        ),
        border: border(AppColors.ink),
        enabledBorder: border(AppColors.ink),
        focusedBorder: border(sf.highlight, AppBorders.width),
        errorBorder: border(scheme.error),
        focusedErrorBorder: border(scheme.error, AppBorders.width),
        hintStyle: text.bodyMedium?.copyWith(color: sf.textMuted),
        labelStyle: text.bodyMedium,
        floatingLabelStyle: text.labelMedium?.copyWith(color: sf.highlight),
        errorStyle: text.bodySmall?.copyWith(color: scheme.error),
        prefixIconColor: sf.textMuted,
        suffixIconColor: sf.textMuted,
      ),

      cardTheme: CardThemeData(
        elevation: 0,
        margin: EdgeInsets.zero,
        color: sf.surfaceElevated,
        shape: const RoundedRectangleBorder(borderRadius: AppRadius.lgAll, side: inkSide),
      ),

      chipTheme: ChipThemeData(
        shape: const StadiumBorder(),
        side: const BorderSide(color: AppColors.ink, width: AppBorders.thin),
        backgroundColor: sf.surfaceElevated,
        selectedColor: selectFill,
        labelStyle: text.labelMedium?.copyWith(color: sf.ink),
        secondaryLabelStyle: text.labelMedium?.copyWith(color: onSelect),
        checkmarkColor: onSelect,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      ),

      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected) ? Colors.white : sf.textMuted,
        ),
        trackColor: WidgetStateProperty.resolveWith(
          (s) =>
              s.contains(WidgetState.selected) ? selectFill : sf.surfaceSunken,
        ),
        trackOutlineColor: WidgetStateProperty.resolveWith(
          (s) => AppColors.ink,
        ),
      ),

      sliderTheme: SliderThemeData(
        activeTrackColor: sf.highlight,
        inactiveTrackColor: sf.surfaceSunken,
        thumbColor: Colors.white,
        overlayColor: sf.highlight.withValues(alpha: 0.12),
        trackHeight: 6,
      ),

      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: sf.surfaceElevated,
        modalBackgroundColor: sf.surfaceElevated,
        surfaceTintColor: Colors.transparent,
        showDragHandle: true,
        dragHandleColor: sf.ink,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(
            top: Radius.circular(AppRadius.xl),
          ),
          side: inkSide,
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: sf.surfaceElevated,
        surfaceTintColor: Colors.transparent,
        shape: boxShape,
        titleTextStyle: text.headlineSmall,
        contentTextStyle: text.bodyMedium,
      ),
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: AppColors.ink900,
        contentTextStyle: text.bodyMedium?.copyWith(color: Colors.white),
        actionTextColor:
            AppColors.roseSoft, // on the dark snackbar in both themes
        shape: const RoundedRectangleBorder(
          borderRadius: AppRadius.mdAll,
          side: BorderSide(color: AppColors.lime, width: AppBorders.thin),
        ),
        elevation: 0,
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(
        color: isDark ? sf.highlight : scheme.primary,
        linearTrackColor: sf.surfaceSunken,
        circularTrackColor: Colors.transparent,
      ),

      // Pages pushed outside GoRouter's custom transitions (e.g. dialogs'
      // full-screen routes) still get the brand motion; iOS keeps swipe-back.
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: SharedAxisPageTransitionsBuilder(
            transitionType: SharedAxisTransitionType.horizontal,
          ),
          TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.macOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.windows: SharedAxisPageTransitionsBuilder(
            transitionType: SharedAxisTransitionType.horizontal,
          ),
          TargetPlatform.linux: SharedAxisPageTransitionsBuilder(
            transitionType: SharedAxisTransitionType.horizontal,
          ),
        },
      ),
    );
  }
}
