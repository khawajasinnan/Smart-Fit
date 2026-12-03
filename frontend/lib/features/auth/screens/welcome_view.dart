import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter/scheduler.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/router/app_router.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/features/auth/screens/onboarding_screen.dart';
import 'package:smartfit/shared_widgets/sf_brand.dart';
import 'package:smartfit/shared_widgets/sf_button.dart';
import 'package:smartfit/shared_widgets/garment_looks.dart';
import 'package:smartfit/shared_widgets/sf_entrance.dart';
import 'package:smartfit/shared_widgets/sf_flat_art.dart';
import 'package:smartfit/shared_widgets/sf_glass_card.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';
import 'package:smartfit/shared_widgets/zayn_avatar.dart';

/// The landing page a signed-out user sees (shown by the splash at `/`).
///
/// A scrolling page — hero with a garment showcase (flat drawings, 25 Nov 2026), the numbers behind the
/// app, what it does, how it works, the brands, and Zeno — with the sign-up /
/// log-in buttons pinned at the bottom so they are always one tap away.
/// Every number shown is real (catalog brands, hairstyle library).
class WelcomeView extends StatelessWidget {
  const WelcomeView({super.key});

  Future<void> _getStarted(BuildContext context) async {
    var seen = false;
    try {
      final prefs = await SharedPreferences.getInstance();
      seen = prefs.getBool(OnboardingScreen.seenKey) ?? false;
    } catch (_) {
      // Preferences unavailable — show the intro.
    }
    if (!context.mounted) return;
    context.push(seen ? RoutePaths.register : RoutePaths.onboarding);
  }

  @override
  Widget build(BuildContext context) {
    final bottomInset = MediaQuery.paddingOf(context).bottom;
    // Room for the pinned call-to-action panel.
    final panelSpace = 150.0 + bottomInset;

    return Stack(
      children: [
        CustomScrollView(
          slivers: [
            SliverToBoxAdapter(
              child: _TopBar(onLogin: () => context.push(RoutePaths.login)),
            ),
            const SliverToBoxAdapter(child: _Hero()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xl)),
            const SliverToBoxAdapter(child: _Stats()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xl)),
            const SliverToBoxAdapter(child: _DailyQuote()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xxxl)),
            const SliverToBoxAdapter(child: _Features()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xxxl)),
            const SliverToBoxAdapter(child: _HowItWorks()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xxxl)),
            const SliverToBoxAdapter(child: _Brands()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xxxl)),
            const SliverToBoxAdapter(child: _MeetZayn()),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpace.xl)),
            const SliverToBoxAdapter(
              child: Center(child: SFTagline(fontSize: 15)),
            ),
            SliverToBoxAdapter(child: SizedBox(height: panelSpace)),
          ],
        ),
        Positioned(
          left: 0,
          right: 0,
          bottom: 0,
          child: _CtaPanel(
            onGetStarted: () => _getStarted(context),
            onLogin: () => context.push(RoutePaths.login),
          ),
        ),
      ],
    );
  }
}

// ── Top bar ─────────────────────────────────────────────────────────────────

class _TopBar extends StatelessWidget {
  const _TopBar({required this.onLogin});

  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return SafeArea(
      bottom: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(
          AppSpace.gutter,
          AppSpace.sm,
          AppSpace.md,
          0,
        ),
        child: SFEntrance(
          child: Row(
            children: [
              const SFLogoMark(size: 34),
              const SizedBox(width: AppSpace.xs),
              const Flexible(child: FittedBox(child: SFWordmark(fontSize: 22))),
              const Spacer(),
              OutlinedButton(
                onPressed: onLogin,
                style: OutlinedButton.styleFrom(
                  foregroundColor: sf.ink,
                  side: BorderSide(color: sf.divider, width: 1.5),
                  shape: const StadiumBorder(),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 18,
                    vertical: 8,
                  ),
                  textStyle: context.tt.labelLarge,
                ),
                child: const Text('Log in'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ── Hero ────────────────────────────────────────────────────────────────────

class _Hero extends StatelessWidget {
  const _Hero();

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final headline = context.tt.displayMedium!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: AppSpace.lg),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SFEntrance(index: 1, child: _Eyebrow()),
              const SizedBox(height: AppSpace.sm),
              SFEntrance(
                index: 2,
                child: Semantics(
                  header: true,
                  label: 'Get your fit now!',
                  excludeSemantics: true,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Get your', style: headline),
                      GradientText('fit now!', style: headline),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: AppSpace.sm),
              SFEntrance(
                index: 3,
                child: Text(
                  'Your AI stylist for Pakistani fashion. Outfits picked for your body, size, '
                  'skin tone and occasion, tried on your own photo before you buy.',
                  style: context.tt.bodyLarge?.copyWith(color: sf.textMuted),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpace.lg),
        const SFEntrance(index: 4, child: _Showcase()),
      ],
    );
  }
}

class _Eyebrow extends StatelessWidget {
  const _Eyebrow();

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: sf.surfaceElevated,
        borderRadius: AppRadius.pillAll,
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 8,
            height: 8,
            decoration: BoxDecoration(
              color: AppColors.pink,
              shape: BoxShape.circle,
            ),
          ),
          const SizedBox(width: 8),
          Flexible(
            child: Text(
              'Stylist · try-on · hair · look score',
              style: context.tt.labelSmall?.copyWith(
                color: sf.ink,
                letterSpacing: 0,
              ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}

/// The showcase: a simple flat drawing of a garment (25 Nov 2026, the user's choice: no 3D), with
/// chips to switch between the pieces, Zeno's bubble and a look score floating over it.
class _Showcase extends StatefulWidget {
  const _Showcase();

  @override
  State<_Showcase> createState() => _ShowcaseState();
}

class _ShowcaseState extends State<_Showcase> {
  static const _pieces = [
    (Garment3D.kameez, 'Kameez'),
    (Garment3D.kurta, 'Kurta'),
    (Garment3D.waistcoat, 'Waistcoat'),
    (Garment3D.jeans, 'Jeans'),
    (Garment3D.shirt, 'Shirt'),
  ];

  /// Opens on a different piece than last time, and every piece is in this launch's colour.
  late int _index = math.max(
    0,
    _pieces.indexWhere(
      (p) => p.$1 == GarmentLooks.current.piece(GarmentLooks.welcome),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final (garment, _) = _pieces[_index];
    final look = GarmentLooks.current.look(garment);
    return Column(
      children: [
        SizedBox(
          height: 40,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
            itemCount: _pieces.length,
            separatorBuilder: (_, _) => const SizedBox(width: AppSpace.xs),
            itemBuilder: (context, i) {
              final selected = i == _index;
              return ChoiceChip(
                label: Text(_pieces[i].$2),
                selected: selected,
                showCheckmark: false,
                labelStyle: context.tt.labelLarge?.copyWith(
                  color: sf.ink, // ink on the pink selection too
                ),
                onSelected: (_) => setState(() => _index = i),
              );
            },
          ),
        ),
        const SizedBox(height: AppSpace.sm),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
          child: AspectRatio(
            aspectRatio: 4 / 4.6,
            child: Container(
              clipBehavior: Clip.antiAlias,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(AppRadius.xl),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x332E1F5E),
                    blurRadius: 30,
                    offset: Offset(0, 16),
                  ),
                ],
              ),
              child: Stack(
                fit: StackFit.expand,
                children: [
                  AnimatedSwitcher(
                    duration: context.reduceMotion
                        ? Duration.zero
                        : const Duration(milliseconds: 520),
                    switchInCurve: AppCurves.enter,
                    transitionBuilder: (child, a) => FadeTransition(
                      opacity: a,
                      child: ScaleTransition(
                        scale: Tween(begin: 0.94, end: 1.0).animate(a),
                        child: child,
                      ),
                    ),
                    child: SFFlatStage(
                      key: ValueKey(look.id),
                      art: FlatArt.of(garment),
                      colour: flatColourOf(look),
                      semanticsLabel: look.colour.isEmpty ? null : look.label,
                      padding: const EdgeInsets.fromLTRB(36, 60, 36, 56),
                    ),
                  ),
                  const Positioned(
                    top: 14,
                    left: 14,
                    child: IgnorePointer(child: _ZaynBubble()),
                  ),
                  const Positioned(
                    bottom: 14,
                    right: 14,
                    child: IgnorePointer(child: _ScoreChip()),
                  ),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

/// Zeno's speech bubble over the showcase.
class _ZaynBubble extends StatelessWidget {
  const _ZaynBubble();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(4, 4, 12, 4),
      decoration: BoxDecoration(
        color: AppColors.surface1,
        borderRadius: AppRadius.pillAll,
        border: Border.all(color: AppColors.ink, width: AppBorders.thin),
        boxShadow: AppShadows.sm,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const ZaynAvatar(size: 26),
          const SizedBox(width: 8),
          Text(
            'Weekend plans? Try this.',
            style: context.tt.labelMedium?.copyWith(color: AppColors.ink),
          ),
        ],
      ),
    );
  }
}

/// The look-score chip over the showcase.
class _ScoreChip extends StatelessWidget {
  const _ScoreChip();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: AppRadius.mdAll,
        boxShadow: AppShadows.sm,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Text(
            '87',
            style: context.tt.titleLarge?.copyWith(
              color: AppColors.rose,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(width: 8),
          Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Look score',
                style: context.tt.labelSmall?.copyWith(color: AppColors.ink700),
              ),
              Text(
                'Great for a day out',
                style: context.tt.labelSmall?.copyWith(color: AppColors.ink900),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

// ── Numbers ─────────────────────────────────────────────────────────────────

class _Stats extends StatelessWidget {
  const _Stats();

  // Real figures: catalog brands and products (scraper, Nov 2026) and the
  // hairstyle library (CelebAMask-HQ styles).
  static const _items = [
    ('60+', 'Pakistani\nbrands'),
    ('25k+', 'real\nproducts'),
    ('80', 'hairstyles\nto try'),
  ];

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
      child: SFEntrance(
        index: 5,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: AppSpace.md),
          decoration: BoxDecoration(
            color: sf.surfaceElevated,
            borderRadius: AppRadius.lgAll,
            border: Border.all(color: AppColors.ink, width: AppBorders.width),
          ),
          child: IntrinsicHeight(
            child: Row(
              children: [
                for (var i = 0; i < _items.length; i++) ...[
                  if (i > 0)
                    VerticalDivider(width: 1, thickness: 1, color: sf.divider),
                  Expanded(
                    child: Semantics(
                      label:
                          '${_items[i].$1} ${_items[i].$2.replaceAll('\n', ' ')}',
                      excludeSemantics: true,
                      child: Column(
                        children: [
                          FittedBox(
                            child: Text(
                              _items[i].$1,
                              style: context.tt.headlineMedium?.copyWith(
                                fontWeight: FontWeight.w700,
                                color: i == 1 ? sf.accentText : sf.ink,
                              ),
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            _items[i].$2,
                            textAlign: TextAlign.center,
                            style: context.tt.labelMedium?.copyWith(
                              color: sf.textMuted,
                              height: 1.2,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _DailyQuote extends StatefulWidget {
  const _DailyQuote();

  @override
  State<_DailyQuote> createState() => _DailyQuoteState();
}

class _DailyQuoteState extends State<_DailyQuote> {
  static const _quotes = [
    'Wear what makes the mirror feel like a friend.',
    'Your style is a small love letter to the person you are becoming.',
    'A good outfit does not change you. It lets more of you show.',
    'Getting dressed can be one small way to be kind to yourself.',
  ];

  var _index = 0;
  var _copied = false;

  void _showAnother() {
    HapticFeedback.selectionClick();
    setState(() {
      _index = (_index + 1) % _quotes.length;
      _copied = false;
    });
  }

  Future<void> _copyQuote() async {
    await Clipboard.setData(ClipboardData(text: _quotes[_index]));
    if (!mounted) return;
    HapticFeedback.selectionClick();
    setState(() => _copied = true);
  }

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
      child: SFEntrance(
        index: 6,
        child: SFGlassCard(
          padding: const EdgeInsets.all(AppSpace.lg),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    Icons.chat_bubble_outline_rounded,
                    color: sf.accentText,
                    size: 19,
                  ),
                  const SizedBox(width: AppSpace.xs),
                  Expanded(
                    child: Text(
                      'A little style note',
                      style: context.tt.labelSmall?.copyWith(
                        color: sf.textMuted,
                        letterSpacing: 0,
                      ),
                    ),
                  ),
                  IconButton(
                    tooltip: 'Show another quote',
                    onPressed: _showAnother,
                    icon: Icon(Icons.refresh_rounded, color: sf.accentText),
                  ),
                ],
              ),
              Text(
                _quotes[_index],
                key: ValueKey(_index),
                style: AppTextStyles.quoteVibrant.copyWith(
                  color: sf.ink,
                  fontSize: 27,
                  height: 1.18,
                ),
              ),
              const SizedBox(height: AppSpace.sm),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'An original from SmartFit',
                      style: context.tt.bodySmall?.copyWith(
                        color: sf.textMuted,
                      ),
                    ),
                  ),
                  TextButton.icon(
                    onPressed: _copyQuote,
                    icon: Icon(
                      _copied
                          ? Icons.check_rounded
                          : Icons.content_copy_rounded,
                      size: 17,
                    ),
                    label: Text(_copied ? 'Copied' : 'Copy'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ── What it does ────────────────────────────────────────────────────────────

class _Feature {
  const _Feature(
    this.title,
    this.body, {
    this.icon,
    this.zayn = false,
    this.pink = false,
  });

  final String title;
  final String body;
  final IconData? icon;
  final bool zayn;
  final bool pink;
}

class _Features extends StatelessWidget {
  const _Features();

  static const _items = [
    _Feature(
      'Chat with Zeno or Aiza',
      'Tell your stylist the occasion, mood and budget. You get full outfits and why they work.',
      zayn: true,
    ),
    _Feature(
      'Virtual try-on',
      'See the outfit on your own photo before you spend a rupee.',
      icon: Icons.checkroom_rounded,
    ),
    _Feature(
      'Hairstyles',
      'Styles matched to your face shape, previewed on you.',
      icon: Icons.content_cut_rounded,
      pink: true,
    ),
    _Feature(
      'Look score',
      'Every look rated out of 100 for colour, fit and occasion, with tips.',
      icon: Icons.insights_rounded,
    ),
    _Feature(
      'Body scan',
      'Measurements from your photos, so the size you pick fits.',
      icon: Icons.straighten_rounded,
    ),
    _Feature(
      'Shop real brands',
      'Live prices from Pakistani stores. Save favourites for later.',
      icon: Icons.shopping_bag_outlined,
      pink: true,
    ),
  ];

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _SectionTitle(
            eyebrow: 'What it does',
            title: 'Everything for\nyour fit, in one app.',
          ),
          const SizedBox(height: AppSpace.lg),
          LayoutBuilder(
            builder: (context, c) {
              final cols = c.maxWidth < 300 ? 1 : 2;
              final itemW = (c.maxWidth - AppSpace.sm * (cols - 1)) / cols;
              return Wrap(
                spacing: AppSpace.sm,
                runSpacing: AppSpace.sm,
                children: [
                  for (final f in _items)
                    SizedBox(
                      width: itemW,
                      child: _FeatureCard(feature: f),
                    ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}

class _FeatureCard extends StatelessWidget {
  const _FeatureCard({required this.feature});

  final _Feature feature;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Container(
      constraints: const BoxConstraints(minHeight: 168),
      padding: const EdgeInsets.all(AppSpace.md),
      decoration: BoxDecoration(
        color: sf.surfaceElevated,
        borderRadius: AppRadius.lgAll,
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (feature.zayn)
            const ZaynAvatar(size: 40)
          else
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: context.cs.primaryContainer,
                borderRadius: AppRadius.smAll,
              ),
              child: Icon(
                feature.icon,
                size: 22,
                color: feature.pink ? AppColors.pink : sf.highlight,
              ),
            ),
          const SizedBox(height: AppSpace.sm),
          Text(
            feature.title,
            style: context.tt.titleMedium?.copyWith(
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            feature.body,
            style: context.tt.bodySmall?.copyWith(
              color: sf.textMuted,
              height: 1.35,
            ),
          ),
        ],
      ),
    );
  }
}

// ── How it works ────────────────────────────────────────────────────────────

class _HowItWorks extends StatelessWidget {
  const _HowItWorks();

  static const _steps = [
    (
      'Build your profile',
      'Gender, measurements, skin tone and style. About two minutes.',
    ),
    (
      'Ask your stylist',
      "Say where you're going — a mehndi, the office, a weekend out — and your budget.",
    ),
    (
      'Try it on, then shop',
      "Preview it on you, score the look, and buy from the brand's own store.",
    ),
  ];

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _SectionTitle(
            eyebrow: 'How it works',
            title: 'Three steps to\nyour next outfit.',
          ),
          const SizedBox(height: AppSpace.lg),
          for (var i = 0; i < _steps.length; i++)
            IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Column(
                    children: [
                      Container(
                        width: 36,
                        height: 36,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: sf.brand,
                          shape: BoxShape.circle,
                        ),
                        child: Text(
                          '${i + 1}',
                          style: context.tt.titleMedium?.copyWith(
                            color: sf.onBrand,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      if (i < _steps.length - 1)
                        Expanded(
                          child: Container(
                            width: 2,
                            margin: const EdgeInsets.symmetric(vertical: 4),
                            color: sf.divider,
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(width: AppSpace.md),
                  Expanded(
                    child: Padding(
                      padding: EdgeInsets.only(
                        top: 6,
                        bottom: i < _steps.length - 1 ? AppSpace.lg : 0,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            _steps[i].$1,
                            style: context.tt.titleMedium?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            _steps[i].$2,
                            style: context.tt.bodyMedium?.copyWith(
                              color: sf.textMuted,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

// ── Brands ──────────────────────────────────────────────────────────────────

class _Brands extends StatelessWidget {
  const _Brands();

  // A selection of the brands in the catalog (backend/shared/feed_brands.py).
  static const names = [
    'Outfitters',
    'Breakout',
    'Sana Safinaz',
    'Edenrobe',
    'Junaid Jamshed',
    'Maria.B',
    'Engine',
    'Diners',
    'Zellbury',
    'Alkaram Studio',
    'Nishat Linen',
    'Limelight',
    'Charcoal',
    'Rastah',
    'Cambridge',
    'Uniworth',
    'Beechtree',
    'Baroque',
    'Lulusar',
    'Zeen',
    'Generation',
    'Cougar',
  ];

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Padding(
          padding: EdgeInsets.symmetric(horizontal: AppSpace.gutter),
          child: _SectionTitle(
            eyebrow: 'Shop the brands',
            title: 'Real stock from\n60+ Pakistani brands.',
          ),
        ),
        const SizedBox(height: AppSpace.lg),
        Semantics(
          label: 'Brands include ${names.join(', ')}',
          excludeSemantics: true,
          child: const _BrandMarquee(names: names),
        ),
      ],
    );
  }
}

/// Brand names drifting sideways in an endless loop (still, and scrollable by
/// hand, under reduce-motion).
class _BrandMarquee extends StatefulWidget {
  const _BrandMarquee({required this.names});

  final List<String> names;

  @override
  State<_BrandMarquee> createState() => _BrandMarqueeState();
}

class _BrandMarqueeState extends State<_BrandMarquee>
    with SingleTickerProviderStateMixin {
  static const _pixelsPerSecond = 28.0;

  final ScrollController _scroll = ScrollController();
  late final Ticker _ticker = createTicker(_tick);
  Duration _last = Duration.zero;
  bool _still = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _still = context.reduceMotion;
    if (_still) {
      if (_ticker.isActive) _ticker.stop();
    } else if (!_ticker.isActive) {
      _last = Duration.zero;
      _ticker.start();
    }
  }

  void _tick(Duration elapsed) {
    final dt = (elapsed - _last).inMicroseconds / 1e6;
    _last = elapsed;
    if (!_scroll.hasClients || !_scroll.position.hasContentDimensions) return;
    final p = _scroll.position;
    // The row holds the names twice; jump back one copy to loop seamlessly.
    final copy = (p.maxScrollExtent + p.viewportDimension) / 2;
    if (copy <= 0) return;
    var next = p.pixels + _pixelsPerSecond * dt;
    if (next >= copy) next -= copy;
    _scroll.jumpTo(next.clamp(0.0, p.maxScrollExtent));
  }

  @override
  void dispose() {
    _ticker.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final names = _still ? widget.names : [...widget.names, ...widget.names];
    return SizedBox(
      height: 44,
      child: SingleChildScrollView(
        controller: _scroll,
        scrollDirection: Axis.horizontal,
        physics: _still
            ? const ClampingScrollPhysics()
            : const NeverScrollableScrollPhysics(),
        padding: EdgeInsets.symmetric(horizontal: _still ? AppSpace.gutter : 0),
        child: Row(
          children: [
            for (var i = 0; i < names.length; i++)
              Container(
                margin: const EdgeInsets.only(right: AppSpace.xs),
                padding: const EdgeInsets.symmetric(horizontal: 16),
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: i % 5 == 2
                      ? AppColors.pink.withValues(alpha: 0.12)
                      : sf.surfaceElevated,
                  borderRadius: AppRadius.pillAll,
                  border: Border.all(
                    color: i % 5 == 2
                        ? AppColors.pink.withValues(alpha: 0.5)
                        : sf.divider,
                  ),
                ),
                child: Text(
                  names[i],
                  style: context.tt.labelLarge?.copyWith(color: sf.ink),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

// ── Meet Zeno and Aiza (25 Nov 2026: the user's two stylist characters) ───────────────────────────────────────────────────────────────

class _MeetZayn extends StatelessWidget {
  const _MeetZayn();

  @override
  Widget build(BuildContext context) {
    final tt = context.tt;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpace.gutter),
      child: Container(
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [SFGarmentStage.colours(context).$1, SFGarmentStage.colours(context).$2],
          ),
          borderRadius: AppRadius.xlAll,
          border: Border.all(color: AppColors.ink, width: AppBorders.width),
          boxShadow: AppShadows.md,
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(
                  AppSpace.lg,
                  AppSpace.lg,
                  0,
                  AppSpace.lg,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Meet your AI stylist',
                      style: tt.labelSmall?.copyWith(
                        color: AppColors.ink,
                        letterSpacing: 0,
                      ),
                    ),
                    const SizedBox(height: AppSpace.xs),
                    Text(
                      "Hi, we're Zeno and Aiza. Tell us where you're going and we'll find your fit.",
                      style: tt.titleLarge?.copyWith(
                        color: AppColors.ink,
                        fontWeight: FontWeight.w700,
                        height: 1.25,
                      ),
                    ),
                    const SizedBox(height: AppSpace.sm),
                    Text(
                      'Your stylist knows your size, your colours and your budget.',
                      style: tt.bodySmall?.copyWith(
                        color: AppColors.ink.withValues(alpha: 0.8),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            ExcludeSemantics(
              child: SizedBox(
                width: 150,
                height: 170,
                child: Stack(
                  clipBehavior: Clip.none,
                  children: [
                    for (final (asset, left) in const [
                      ('assets/mascot/v3/zeno_present.webp', -6.0),
                      ('assets/mascot/v3/aiza_present.webp', 52.0),
                    ])
                      Positioned(
                        left: left,
                        bottom: 0,
                        height: 170,
                        child: Image.asset(
                          asset,
                          fit: BoxFit.contain,
                          alignment: Alignment.bottomCenter,
                          filterQuality: FilterQuality.medium,
                          errorBuilder: (_, _, _) => const SizedBox.shrink(),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ── Shared bits ─────────────────────────────────────────────────────────────

class _SectionTitle extends StatelessWidget {
  const _SectionTitle({required this.eyebrow, required this.title});

  final String eyebrow;
  final String title;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      header: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            eyebrow,
            style: context.tt.labelSmall?.copyWith(
              color: context.sf.accentText,
              letterSpacing: 0,
            ),
          ),
          const SizedBox(height: AppSpace.xs),
          Text(
            title,
            style: context.tt.headlineSmall?.copyWith(
              fontWeight: FontWeight.w700,
              height: 1.15,
            ),
          ),
        ],
      ),
    );
  }
}

/// Sign-up and log-in, pinned to the bottom over the scrolling page.
class _CtaPanel extends StatelessWidget {
  const _CtaPanel({required this.onGetStarted, required this.onLogin});

  final VoidCallback onGetStarted;
  final VoidCallback onLogin;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final bg = Theme.of(context).scaffoldBackgroundColor;
    return DecoratedBox(
      decoration: BoxDecoration(
        // Fades the page out above the panel instead of a hard edge.
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [bg.withValues(alpha: 0), bg.withValues(alpha: 0.96), bg],
          stops: const [0, 0.22, 1],
        ),
      ),
      child: Padding(
        padding: EdgeInsets.fromLTRB(
          AppSpace.gutter,
          AppSpace.xl,
          AppSpace.gutter,
          AppSpace.xs + MediaQuery.paddingOf(context).bottom,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SFEntrance(
              index: 6,
              child: SFButton(
                label: 'Get started',
                trailingIcon: Icons.arrow_forward_rounded,
                onPressed: onGetStarted,
              ),
            ),
            SFEntrance(
              index: 7,
              child: Center(
                child: TextButton(
                  onPressed: onLogin,
                  child: Text.rich(
                    TextSpan(
                      text: 'Already have an account? ',
                      style: context.tt.bodyMedium,
                      children: [
                        TextSpan(
                          text: 'Log in',
                          style: context.tt.bodyMedium?.copyWith(
                            color: sf.accentText,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
