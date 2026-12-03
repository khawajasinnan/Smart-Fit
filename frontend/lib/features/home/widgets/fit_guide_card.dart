import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:smartfit/core/providers/supabase_provider.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/features/profile/data/models/user_profile_model.dart';
import 'package:smartfit/features/profile/providers/profile_provider.dart';
import 'package:smartfit/features/recommendation/data/services/scraper_api_service.dart';
import 'package:smartfit/features/recommendation/widgets/product_card_widget.dart';
import 'package:smartfit/shared_widgets/pressable.dart';
import 'package:smartfit/shared_widgets/sf_loader.dart';

/// One cut in the fit guide: its 3D picture (assets/garments/fits/, tool/garments/), what it
/// looks like, who it suits, how to size it, and the catalog search that finds it.
class FitReference {
  const FitReference({
    required this.name,
    required this.asset,
    required this.looks,
    required this.suits,
    required this.sizing,
    required this.search,
  });

  final String name;
  final String asset;
  final String looks;
  final String suits;
  final String sizing;

  /// Sent to the catalog search ("slim fit t-shirt"); the shopper's own size is applied there.
  final String search;
}

const topFits = [
  FitReference(
    name: 'Slim',
    asset: 'assets/garments/fits/tee_slim.webp',
    looks: 'Follows the body closely through the chest and waist; shorter sleeves sit high on the arm.',
    suits: 'Lean and athletic builds, and anyone who likes a sharp, tidy line.',
    sizing: 'Buy your usual size. Between sizes? Go up, slim cuts leave no room.',
    search: 'slim fit t-shirt',
  ),
  FitReference(
    name: 'Regular',
    asset: 'assets/garments/fits/tee_regular.webp',
    looks: 'Straight from the chest down with a little ease; the shoulder seam sits on the shoulder.',
    suits: 'Every body shape. The safest choice when you are not sure.',
    sizing: 'Your usual size.',
    search: 'regular fit t-shirt',
  ),
  FitReference(
    name: 'Oversized',
    asset: 'assets/garments/fits/tee_oversized.webp',
    looks: 'Dropped shoulders, wide body and longer sleeves for a relaxed, streetwear drape.',
    suits: 'Slim and rectangle shapes; pair it with slim or straight bottoms to keep balance.',
    sizing: 'Your usual size already fits oversized. Size up only for an extra-baggy look.',
    search: 'oversized t-shirt',
  ),
];

const bottomFits = [
  FitReference(
    name: 'Slim',
    asset: 'assets/garments/fits/jeans_slim.webp',
    looks: 'Narrow through the thigh and tapered to the ankle.',
    suits: 'Lean legs, and looser tops that need a slim base.',
    sizing: 'Match your waist; if the thigh feels tight, try the next waist size.',
    search: 'slim fit jeans',
  ),
  FitReference(
    name: 'Straight',
    asset: 'assets/garments/fits/jeans_straight.webp',
    looks: 'The same width from the knee to the hem: classic and easy.',
    suits: 'Almost every body shape, with any top.',
    sizing: 'Your usual waist size.',
    search: 'straight fit jeans',
  ),
  FitReference(
    name: 'Wide leg',
    asset: 'assets/garments/fits/jeans_wide.webp',
    looks: 'Roomy from the hip down, with a wide hem that moves as you walk.',
    suits: 'Pear and hourglass shapes, and fitted or cropped tops.',
    sizing: 'Fit the waist; the leg is meant to be loose.',
    search: 'wide leg jeans',
  ),
];

/// "Fit guide" on Home (21 Nov 2026, the user's request for clothing and fit references): the
/// cuts of tops and jeans side by side as 3D pictures; tap one for what it means and pieces
/// in that cut in the shopper's size.
class FitGuideCard extends StatefulWidget {
  const FitGuideCard({super.key});

  @override
  State<FitGuideCard> createState() => _FitGuideCardState();
}

class _FitGuideCardState extends State<FitGuideCard> {
  bool _tops = true;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final fits = _tops ? topFits : bottomFits;
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 18),
      decoration: BoxDecoration(
        color: sf.surfaceElevated,
        borderRadius: BorderRadius.circular(AppRadius.lg + 2),
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
        boxShadow: sf.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Semantics(
                  header: true,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Fit guide', style: context.tt.labelSmall?.copyWith(color: sf.accentText, letterSpacing: 0)),
                      const SizedBox(height: 2),
                      Text('How each cut sits', style: context.tt.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
                    ],
                  ),
                ),
              ),
              SegmentedButton<bool>(
                showSelectedIcon: false,
                style: const ButtonStyle(visualDensity: VisualDensity.compact),
                segments: const [
                  ButtonSegment(value: true, label: Text('Tops')),
                  ButtonSegment(value: false, label: Text('Jeans')),
                ],
                selected: {_tops},
                onSelectionChanged: (s) => setState(() => _tops = s.first),
              ),
            ],
          ),
          const SizedBox(height: 14),
          AnimatedSwitcher(
            duration: context.reduceMotion ? Duration.zero : AppDurations.slow,
            switchInCurve: AppCurves.enter,
            transitionBuilder: (child, a) => FadeTransition(
              opacity: a,
              child: SlideTransition(position: Tween(begin: const Offset(0.04, 0), end: Offset.zero).animate(a), child: child),
            ),
            child: Row(
              key: ValueKey(_tops),
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (var i = 0; i < fits.length; i++) ...[
                  if (i > 0) const SizedBox(width: 10),
                  Expanded(child: _FitTile(fit: fits[i], tall: !_tops)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _FitTile extends StatelessWidget {
  const _FitTile({required this.fit, required this.tall});

  final FitReference fit;
  final bool tall;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Pressable(
      onTap: () => showModalBottomSheet<void>(
        useRootNavigator: true, // above the floating navbar
        context: context,
        isScrollControlled: true,
        showDragHandle: true,
        builder: (_) => FractionallySizedBox(heightFactor: 0.88, child: _FitSheet(fit: fit, tall: tall)),
      ),
      semanticLabel: '${fit.name} fit: ${fit.looks}',
      child: Column(
        children: [
          Container(
            height: tall ? 170 : 128,
            width: double.infinity,
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(color: context.cs.primaryContainer.withValues(alpha: context.isDark ? 0.45 : 0.6), borderRadius: AppRadius.mdAll),
            child: Image.asset(fit.asset, fit: BoxFit.contain, errorBuilder: (_, _, _) => const SizedBox.shrink()),
          ),
          const SizedBox(height: 8),
          Text(fit.name, style: context.tt.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
          Text('See it', style: context.tt.labelSmall?.copyWith(color: sf.accentText, letterSpacing: 0.4)),
        ],
      ),
    );
  }
}

/// A fit explained, with pieces in that cut in the shopper's own size (catalog search, no Gemini).
class _FitSheet extends ConsumerWidget {
  const _FitSheet({required this.fit, required this.tall});

  final FitReference fit;
  final bool tall;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final userId = ref.watch(currentUserProvider.select((u) => u?.id));
    final UserProfileModel? profile = userId == null ? null : ref.watch(profileNotifierProvider(userId)).valueOrNull;
    final sf = context.sf;
    return ListView(
      padding: const EdgeInsets.fromLTRB(AppSpace.gutter, 0, AppSpace.gutter, AppSpace.xl),
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 110,
              height: tall ? 190 : 130,
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(color: context.cs.primaryContainer.withValues(alpha: 0.6), borderRadius: AppRadius.mdAll),
              child: Image.asset(fit.asset, fit: BoxFit.contain, errorBuilder: (_, _, _) => const SizedBox.shrink()),
            ),
            const SizedBox(width: AppSpace.md),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${fit.name} fit', style: context.tt.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 6),
                  Text(fit.looks, style: context.tt.bodyMedium?.copyWith(color: sf.ink)),
                ],
              ),
            ),
          ],
        ),
        const SizedBox(height: AppSpace.md),
        _Fact(icon: Icons.accessibility_new_rounded, title: 'Who it suits', body: fit.suits),
        _Fact(icon: Icons.straighten_rounded, title: 'How to size it', body: fit.sizing),
        const SizedBox(height: AppSpace.md),
        if (profile == null)
          Text('Sign in to see pieces in your size.', style: context.tt.bodyMedium)
        else
          FutureBuilder(
            future: ref.read(scraperApiServiceProvider).searchProducts(profile: profile, userMessage: fit.search, maxProducts: 10),
            builder: (context, snap) {
              if (snap.connectionState != ConnectionState.done) {
                return const Padding(
                  padding: EdgeInsets.symmetric(vertical: AppSpace.xl),
                  child: Center(child: SFLoader(label: 'Finding this cut in your size…')),
                );
              }
              final products = snap.data?.products ?? const [];
              if (products.isEmpty) {
                return Text(snap.data?.message ?? 'Nothing in this cut right now.', style: context.tt.bodyMedium);
              }
              return ProductCarousel(products: products, title: '${fit.name} ${fit.search.contains('jeans') ? 'jeans' : 'tops'} in your size');
            },
          ),
      ],
    );
  }
}

class _Fact extends StatelessWidget {
  const _Fact({required this.icon, required this.title, required this.body});

  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: AppSpace.sm),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: context.sf.highlight),
          const SizedBox(width: AppSpace.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: context.tt.titleSmall),
                const SizedBox(height: 2),
                Text(body, style: context.tt.bodyMedium),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
