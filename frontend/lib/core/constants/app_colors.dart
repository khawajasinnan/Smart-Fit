import 'package:flutter/material.dart';

/// SmartFit colour tokens — "Neo-brutalism" (30 Nov 2026) in the colours of the app's logo (1 Dec 2026,
/// the user's logo: hot pink #F43F9C, ink #17131F, white; the user's choice: pink is the main colour,
/// purple is gone, lime stays as a small accent). A cream grid-paper page, solid cards with thick ink
/// borders and hard ink shadows, logo-pink buttons with INK text (white on this pink is only 3.5:1).
/// The old names (rose, pink, blush) are kept so every screen follows; their values are the new palette.
///
/// Every text pairing meets WCAG AA (4.5:1): ink on the cream page 16.7:1, muted ink 7:1, ink on the
/// logo pink 5.3:1 and on lime 14.4:1, pink text ([roseText]) on cream 5.2:1; on dark, cream ink on the
/// charcoal cards 12:1 and light pink text 7.1:1 (checked in test/core/theme/app_theme_test.dart).
/// The logo pink itself is a fill, never a text colour on light surfaces.
///
/// Prefer theme-aware access in widgets: `Theme.of(context).colorScheme` and
/// the [SFColors] extension (`context.sf`) adapt to light/dark. The constants
/// here are the raw palette both themes are built from.
class AppColors {
  AppColors._();

  // ─── Brand accent: follows the user (2 Dec 2026, the user: "pink buttons for women, purple for men") ───
  // The stylist on screen (Aiza for women, Zeno for men; StylistChoice) picks the accent; app.dart calls
  // [useAccentFor] and rebuilds the theme. Both accents take INK text (WCAG AA, see app_theme_test).

  /// The logo's own pink (the logo, the chat header's star): never changes.
  static const Color logoPink = Color(0xFFF43F9C);

  /// The men's accent: a bright violet, so ink text on it stays readable (6.7:1).
  static const Color violet = Color(0xFFA78BFA);

  static bool _men = false;

  /// Men (Zeno) get the violet accent, women (Aiza) the pink.
  static void useAccentFor({required bool men}) => _men = men;
  static bool get menAccent => _men;

  /// The accent: buttons, selected chips, the nav button, brand blocks. INK text and icons on it.
  static Color get rose => _men ? violet : logoPink;

  /// Pressed / deeper accent; also accent TEXT on light surfaces: links, labels, "Fit".
  static Color get roseDeep => _men ? const Color(0xFF6D28D9) : const Color(0xFFC2186F);
  static Color get roseText => roseDeep;

  /// The button fill on the dark theme (ink text on it, like light).
  static Color get roseBright => rose;

  /// Accent text and icons on the dark theme.
  static Color get roseSoft => _men ? const Color(0xFFC4B5FD) : const Color(0xFFFF9ECF);

  /// Accent blocks (hero panel, hearts, badges). Ink text goes on it.
  static Color get pink => rose;

  /// Pills and tags that were white: the creamy light green of the cards (2 Dec 2026, the user: "use creamy
  /// light green where there is white").
  static const Color lime = Color(0xFFF7FBEF);

  /// The stylist's name tag in the chat header (2 Dec 2026, the user's choice): neon green.
  static const Color neonGreen = Color(0xFF7CFF4F);
  /// Neon pink and purple for highlighted words (3 Dec 2026, the user: "use pink neon and purple colour to
  /// highlight some words" on Home). Neon pink is a marker behind ink text (readable in both themes).
  static const Color neonPink = Color(0xFFFF3EA5);
  static const Color purpleLight = Color(0xFF7C3AED); // on the light theme
  static const Color purpleDark = Color(0xFFC4A1FF); // on the dark theme

  /// A warm raised neutral (the user's chat bubble, the stylist's disc): a step above the page.
  static const Color surfaceRaised = Color(0xFFE5EDD6); // creamy green, a step deeper

  /// The ink of borders and hard shadows (and text): the logo's ink.
  static const Color ink = Color(0xFF17131F);

  /// Tints for selected chips and soft badges (light / dark theme): a pale accent.
  static Color get blush => _men ? const Color(0xFFEDE7FE) : const Color(0xFFFDE3EF);
  static Color get blushDark => _men ? const Color(0xFF2E1F4F) : const Color(0xFF4A1A33);

  /// Warm gold for small premium details (embroidery-like accents, stars).
  static const Color gold = Color(0xFFC9A25E);

  // ─── Neutrals (light) ───
  static const Color ink900 = ink;
  static const Color ink700 = Color(0xFF2E2836);
  static const Color ink400 = Color(0xFF5A5363);
  static const Color surface0 = Color(0xFFEEF4E2); // page background: creamy light green (2 Dec 2026)
  static const Color surface1 = Color(0xFFF7FBEF); // cards: a lighter creamy green
  static const Color border = ink; // neo-brutalism: every edge is drawn in ink

  // ─── Dark palette: charcoal page, ink borders and shadows still visible ───
  static const Color darkBg = Color(0xFF24202A);
  static const Color darkSurface0 = Color(0xFF24202A);
  static const Color darkSurface1 = Color(0xFF322C38);
  static const Color darkSurface2 = Color(0xFF3E3746);
  static const Color darkInk = Color(0xFFFCF3EA);
  static const Color darkMuted = Color(0xFFCFC5CA);
  static const Color darkBorder = ink;

  // ─── Semantic ───
  static const Color success = Color(0xFF15803D);
  static const Color successDark = Color(0xFF4ADE80);
  static const Color warning = Color(0xFFB45309);
  static const Color warningDark = Color(0xFFF5A524);
  static const Color info = Color(0xFF2563EB);

  // ─── Material roles used across existing screens ───
  static Color get primary => rose;
  static const Color onPrimary = ink; // ink on the logo pink (white would be 3.5:1)
  static Color get primaryContainer => blush;
  static Color get onPrimaryContainer => roseDeep;
  static Color get secondary => rose;
  static const Color onSecondary = ink;

  static const Color tertiary = Color(0xFF855000);

  static const Color background = surface0;
  static const Color onBackground = ink900;
  static const Color surface = surface0;
  static const Color onSurface = ink900;
  static const Color onSurfaceVariant = ink700;

  static const Color surfaceContainerLow = Color(0xFFF4F9EA);
  static const Color surfaceContainer = Color(0xFFEAF2DC);
  static const Color surfaceContainerHigh = Color(0xFFE3ECD3);
  static const Color surfaceContainerHighest = Color(0xFFDBE6C9);

  static const Color inverseSurface = ink900;
  static const Color inverseOnSurface = Color(0xFFFCF3EA);

  static const Color outline = ink;
  static const Color outlineVariant = border;

  static const Color error = Color(0xFFC81E3A); // readable on light (5.6:1)
  static const Color onError = Color(0xFFFFFFFF);
  static const Color errorContainer = Color(0xFFFFDAD6);
  static const Color onErrorContainer = Color(0xFF93000A);
  static const Color darkError = Color(0xFFFB7185);
  static const Color darkErrorContainer = Color(0xFF4C0519);

  // ─── Password strength ───
  static const Color strengthWeak = Color(0xFFEF4444);
  static const Color strengthFair = Color(0xFFF59E0B);
  static const Color strengthGood = Color(0xFF22C55E);
  static const Color strengthStrong = Color(0xFF10B981);

  /// The brand fill: flat logo pink (neo-brutalism has no gradients; kept as a gradient type so existing
  /// widgets work). Text on it: [SFColors.onBrand] (ink).
  static LinearGradient get primaryGradient => LinearGradient(colors: [rose, rose]);
  static LinearGradient get primaryGradientDark => LinearGradient(colors: [roseBright, roseBright]);

  /// The page itself: flat cream (light) / charcoal (dark); the grid lines are drawn by SFScaffold.
  static const LinearGradient pageGradient = LinearGradient(colors: [surface0, surface0]);
  static const LinearGradient pageGradientDark = LinearGradient(colors: [darkBg, darkBg]);

  /// Swatches for the skin-tone picker (SFR-012), keyed by the stored label.
  /// Content colours, not theme colours: identical in light and dark mode.
  static const Map<String, Color> skinToneSwatches = {
    'Fair': Color(0xFFFCE4D6),
    'Light': Color(0xFFF5D0B0),
    'Medium': Color(0xFFD4A574),
    'Olive': Color(0xFFB08D57),
    'Brown': Color(0xFF8B6914),
    'Dark': Color(0xFF5C4033),
  };
}
