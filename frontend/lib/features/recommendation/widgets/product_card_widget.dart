import 'package:flutter/material.dart';
import 'package:smartfit/shared_widgets/tape_rule.dart';
import 'package:flutter/services.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/core/utils/store_link.dart';
import 'package:smartfit/features/recommendation/data/models/product_recommendation_model.dart';
import 'package:smartfit/features/recommendation/providers/loved_fits_provider.dart';
import 'package:smartfit/features/recommendation/providers/taste_feedback_provider.dart';
import 'package:smartfit/features/recommendation/widgets/match_explanation.dart';
import 'package:smartfit/features/tryon/screens/tryon_screen.dart';
import 'package:smartfit/features/wardrobe/providers/wardrobe_provider.dart';
import 'package:smartfit/shared_widgets/safe_network_image.dart';

/// A horizontal carousel of product cards (Zeno's chat, Home's trending picks, culture looks).
/// The cards come in one after another.
class ProductCarousel extends StatelessWidget {
  final List<ProductRecommendation> products;
  final String? searchQuery;

  /// Header text; defaults to "Found N items for you" (chat).
  final String? title;

  /// Shown at the end of the header row (e.g. "Show different picks" on Home).
  final Widget? action;

  const ProductCarousel({
    super.key,
    required this.products,
    this.searchQuery,
    this.title,
    this.action,
  });

  /// Card size (the carousel row is this tall).
  static const double cardWidth = 236;
  static const double cardHeight = 472;

  @override
  Widget build(BuildContext context) {
    if (products.isEmpty) return const SizedBox.shrink();
    final still = context.reduceMotion;

    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // a plain section title over the tailor's tape (unslop, 1 Dec 2026: was a pink icon badge
          // and a tiny tracked label)
          Padding(
            padding: const EdgeInsets.only(bottom: 4, left: 4),
            child: Row(
              children: [
                Flexible(
                  child: Text(
                    title ?? 'Found ${products.length} items for you',
                    style: context.tt.titleMedium?.copyWith(color: context.sf.ink),
                  ),
                ),
                if (action != null) ...[const Spacer(), action!],
              ],
            ),
          ),
          const Padding(
            padding: EdgeInsets.only(left: 4, right: 4, bottom: 12),
            child: TapeRule(),
          ),
          SizedBox(
            height: cardHeight + 16,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              clipBehavior: Clip.none,
              padding: const EdgeInsets.only(bottom: 16),
              itemCount: products.length,
              separatorBuilder: (_, _) => const SizedBox(width: 14),
              itemBuilder: (context, index) {
                final card = ProductCard(product: products[index]);
                if (still) return card;
                final delay = Duration(milliseconds: 70 * index.clamp(0, 6));
                return card
                    .animate()
                    .fadeIn(duration: 450.ms, delay: delay)
                    .slideX(
                      begin: 0.12,
                      curve: Curves.easeOutCubic,
                      duration: 520.ms,
                      delay: delay,
                    )
                    .scaleXY(
                      begin: 0.96,
                      curve: Curves.easeOutCubic,
                      duration: 520.ms,
                      delay: delay,
                    );
              },
            ),
          ),
        ],
      ),
    );
  }
}

/// One product: photo (heart to save it), name, brand, price, freshness, sizes and the shopper's
/// own size, then "More like this" / "Not for me" (they teach the ranking, spec §23.15) and the
/// two actions: try it on, or open it in the brand's store.
class ProductCard extends ConsumerStatefulWidget {
  final ProductRecommendation product;

  const ProductCard({super.key, required this.product});

  @override
  ConsumerState<ProductCard> createState() => _ProductCardState();
}

class _ProductCardState extends ConsumerState<ProductCard> {
  bool _pressed = false;
  bool _hovered = false;

  ProductRecommendation get product => widget.product;

  void _snack(
    String text, {
    SnackBarAction? action,
    Duration duration = const Duration(seconds: 2),
  }) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(content: Text(text), duration: duration, action: action),
      );
  }

  Future<void> _toggleSave(bool isSaved) async {
    final wardrobe = ref.read(wardrobeNotifierProvider.notifier);
    HapticFeedback.lightImpact();
    if (isSaved) {
      wardrobe.removeProduct(product.key);
      _snack(
        'Removed from your wardrobe',
        duration: const Duration(seconds: 1),
      );
    } else {
      wardrobe.saveProduct(product);
      _snack('Saved to your wardrobe', duration: const Duration(seconds: 1));
    }
  }

  Future<void> _toggleMore() async {
    HapticFeedback.lightImpact();
    final nowLoved = await ref
        .read(feedbackActionsProvider)
        .toggleLove(product);
    if (!mounted) return;
    _snack(
      nowLoved
          ? "Noted. You'll see more like this."
          : 'Removed from your likes.',
    );
  }

  @override
  Widget build(BuildContext context) {
    ref.watch(wardrobeNotifierProvider); // the heart follows the wardrobe
    final isSaved = ref
        .read(wardrobeNotifierProvider.notifier)
        .isProductSaved(product.key);
    final isLoved = ref.watch(lovedFitsProvider).contains(product.key);
    final isNope = ref.watch(
      tasteFeedbackProvider.select((t) => t.isDisliked(product)),
    );
    final sf = context.sf;
    final still = context.reduceMotion;

    return AnimatedOpacity(
      opacity: isNope ? 0.45 : 1,
      duration: AppDurations.base,
      child: Listener(
        onPointerDown: (_) => setState(() => _pressed = true),
        onPointerUp: (_) => setState(() => _pressed = false),
        onPointerCancel: (_) => setState(() => _pressed = false),
        child: MouseRegion(
          onEnter: (_) => setState(() => _hovered = true),
          onExit: (_) => setState(() => _hovered = false),
          child: AnimatedScale(
            scale: _pressed && !still ? 0.98 : 1,
            duration: AppDurations.fast,
            curve: Curves.easeOut,
            child: AnimatedContainer(
              duration: AppDurations.base,
              curve: Curves.easeOutCubic,
              width: ProductCarousel.cardWidth,
              height: ProductCarousel.cardHeight,
              clipBehavior: Clip.antiAlias,
              decoration: BoxDecoration(
                color: sf.surfaceElevated,
                borderRadius: BorderRadius.circular(AppRadius.lg),
                // neo-brutalism (30 Nov 2026): ink outline (pink when loved) and a hard ink shadow
                border: Border.all(
                  color: isLoved ? AppColors.pink : AppColors.ink,
                  width: AppBorders.width,
                ),
                boxShadow: [
                  BoxShadow(
                    color: AppColors.ink,
                    offset: Offset(_hovered ? 6 : 4, _hovered ? 6 : 4),
                  ),
                ],
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // ── photo ──
                  SizedBox(
                    height: 214,
                    child: Stack(
                      fit: StackFit.expand,
                      children: [
                        AnimatedScale(
                          scale: _hovered && !still ? 1.05 : 1,
                          duration: const Duration(milliseconds: 600),
                          curve: Curves.easeOutCubic,
                          child:
                              product.imageUrl != null &&
                                  product.imageUrl!.isNotEmpty
                              ? SafeNetworkImage(
                                  imageUrl: product.imageUrl!,
                                  fit: BoxFit.cover,
                                )
                              : ColoredBox(
                                  color: context.cs.surfaceContainerHigh,
                                  child: Icon(
                                    Icons.checkroom_rounded,
                                    size: 40,
                                    color: context.cs.outline,
                                  ),
                                ),
                        ),
                        // a soft fade at the bottom so the photo sits into the card
                        const Positioned(
                          left: 0,
                          right: 0,
                          bottom: 0,
                          height: 40,
                          child: DecoratedBox(
                            decoration: BoxDecoration(
                              gradient: LinearGradient(
                                begin: Alignment.topCenter,
                                end: Alignment.bottomCenter,
                                colors: [Color(0x00000000), Color(0x1F000000)],
                              ),
                            ),
                          ),
                        ),
                        if (product.isLearnedRanking && product.matchScore > 0)
                          Positioned(
                            top: 10,
                            left: 10,
                            child: MatchBadge(product: product),
                          ),
                        Positioned(
                          top: 8,
                          right: 8,
                          child: _HeartButton(
                            saved: isSaved,
                            onTap: () => _toggleSave(isSaved),
                          ),
                        ),
                      ],
                    ),
                  ),
                  // ── facts ──
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(14, 10, 14, 12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(
                            child: ClipRect(
                              // every optional line shown, or large text: the last line is
                              // clipped rather than overflowing the card
                              child: SingleChildScrollView(
                                physics: const NeverScrollableScrollPhysics(),
                                child: _Facts(product: product),
                              ),
                            ),
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: _MoreLikeThis(
                                  active: isLoved,
                                  onTap: _toggleMore,
                                ),
                              ),
                              const SizedBox(width: 6),
                              _NotForMeButton(product: product, active: isNope),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                flex: 4,
                                child: _CardAction(
                                  label: 'Try on',
                                  icon: Icons.threesixty_rounded,
                                  filled: false,
                                  onTap: () => openTryOn(context, ref, product),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                flex: 6,
                                child: _CardAction(
                                  label: 'View on Store',
                                  icon: Icons.open_in_new_rounded,
                                  filled: true,
                                  onTap: () => openStoreLink(
                                    context,
                                    product.productUrl,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Name, brand and price, the price's freshness, the sizes and the shopper's own size.
class _Facts extends StatelessWidget {
  const _Facts({required this.product});

  final ProductRecommendation product;

  @override
  Widget build(BuildContext context) {
    final muted = context.cs.onSurfaceVariant;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          product.title,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: AppTextStyles.titleMd.copyWith(
            color: context.cs.onSurface,
            fontSize: 14,
            height: 1.22,
          ),
        ),
        const SizedBox(height: 4),
        Row(
          children: [
            Expanded(
              child: Text(
                product.brand,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: AppTextStyles.bodySm.copyWith(
                  color: muted,
                  fontSize: 11.5,
                ),
              ),
            ),
            Text(
              product.formattedPrice,
              style: AppTextStyles.titleMd.copyWith(
                color: context.sf.highlight,
                fontSize: 14,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        if (product.freshnessLabel() case final freshness?) ...[
          const SizedBox(height: 4),
          Row(
            children: [
              Icon(
                product.priceCheckedAt != null
                    ? Icons.verified_rounded
                    : Icons.schedule_rounded,
                size: 12,
                color: product.priceCheckedAt != null
                    ? context.sf.success
                    : muted,
              ),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  freshness,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: AppTextStyles.bodySm.copyWith(
                    color: muted,
                    fontSize: 10.5,
                  ),
                ),
              ),
            ],
          ),
        ],
        if (product.sizes.isNotEmpty) ...[
          const SizedBox(height: 5),
          Text(
            'Sizes: ${product.sizes.take(5).join(", ")}',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: AppTextStyles.bodySm.copyWith(
              color: muted,
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
        if (product.recommendedSize != null) ...[
          const SizedBox(height: 6),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            decoration: BoxDecoration(
              color: context.cs.primaryContainer,
              borderRadius: AppRadius.pillAll,
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.straighten_rounded,
                  size: 12,
                  color: context.cs.onPrimaryContainer,
                ),
                const SizedBox(width: 4),
                Flexible(
                  child: Text(
                    'Your Size: ${product.recommendedSize}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AppTextStyles.bodySm.copyWith(
                      color: context.cs.onPrimaryContainer,
                      fontSize: 10.5,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}

/// The save heart: pops and sends out a ring when a product is saved.
class _HeartButton extends StatefulWidget {
  const _HeartButton({required this.saved, required this.onTap});

  final bool saved;
  final VoidCallback onTap;

  @override
  State<_HeartButton> createState() => _HeartButtonState();
}

class _HeartButtonState extends State<_HeartButton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _pop = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 520),
  );

  @override
  void didUpdateWidget(_HeartButton old) {
    super.didUpdateWidget(old);
    if (widget.saved && !old.saved && !context.reduceMotion) {
      _pop.forward(from: 0);
    }
  }

  @override
  void dispose() {
    _pop.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Semantics(
      button: true,
      toggled: widget.saved,
      label: widget.saved
          ? 'Saved to your wardrobe. Tap to remove'
          : 'Save to your wardrobe',
      excludeSemantics: true,
      child: GestureDetector(
        onTap: widget.onTap,
        child: SizedBox(
          width: 40,
          height: 40,
          child: AnimatedBuilder(
            animation: _pop,
            builder: (context, _) {
              final t = _pop.value;
              final scale = t == 0
                  ? 1.0
                  : 1 +
                        0.35 *
                            Curves.easeOut.transform(
                              (1 - (2 * t - 1).abs()).clamp(0.0, 1.0),
                            );
              return Stack(
                alignment: Alignment.center,
                children: [
                  if (t > 0 && t < 1)
                    Container(
                      width: 34 + 26 * t,
                      height: 34 + 26 * t,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: AppColors.pink.withValues(
                            alpha: (1 - t) * 0.8,
                          ),
                          width: 2.5 * (1 - t) + 0.5,
                        ),
                      ),
                    ),
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      color: sf.surfaceElevated.withValues(alpha: 0.92),
                      shape: BoxShape.circle,
                      boxShadow: const [
                        BoxShadow(
                          color: Color(0x1A000000),
                          blurRadius: 6,
                          offset: Offset(0, 2),
                        ),
                      ],
                    ),
                    child: Transform.scale(
                      scale: scale,
                      child: Icon(
                        widget.saved
                            ? Icons.favorite_rounded
                            : Icons.favorite_border_rounded,
                        size: 18,
                        color: widget.saved ? AppColors.pink : sf.textMuted,
                      ),
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

/// "More like this": the ranking leans towards products like it (spec §23.15).
class _MoreLikeThis extends StatelessWidget {
  const _MoreLikeThis({required this.active, required this.onTap});

  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final color = active ? context.cs.onPrimaryContainer : context.cs.onSurface;
    return Semantics(
      button: true,
      toggled: active,
      label: active ? 'More like this, on. Tap to undo' : 'More like this',
      excludeSemantics: true,
      child: GestureDetector(
        onTap: onTap,
        child: AnimatedContainer(
          duration: AppDurations.base,
          curve: Curves.easeOutCubic,
          height: 32,
          padding: const EdgeInsets.symmetric(horizontal: 10),
          decoration: BoxDecoration(
            color: active ? context.cs.primaryContainer : Colors.transparent,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(
              color: active
                  ? sf.highlight.withValues(alpha: 0.5)
                  : context.cs.outlineVariant,
              width: 1.2,
            ),
          ),
          child: Row(
            children: [
              AnimatedSwitcher(
                duration: AppDurations.base,
                transitionBuilder: (child, a) =>
                    ScaleTransition(scale: a, child: child),
                child: Icon(
                  active ? Icons.thumb_up_rounded : Icons.thumb_up_outlined,
                  key: ValueKey(active),
                  size: 14,
                  color: active ? sf.highlight : context.cs.onSurfaceVariant,
                ),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  'More like this',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontFamily: AppTextStyles.bodyFont,
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: color,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The card's two actions: "Try on" (tonal) and "View on Store" (the rose fill).
class _CardAction extends StatelessWidget {
  const _CardAction({
    required this.label,
    required this.icon,
    required this.filled,
    required this.onTap,
  });

  final String label;
  final IconData icon;
  final bool filled;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final fg = filled ? sf.onBrand : sf.highlight;
    return Material(
      color: filled
          ? sf.brand
          : context.cs.primaryContainer.withValues(
              alpha: context.isDark ? 0.6 : 1,
            ),
      borderRadius: AppRadius.pillAll,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadius.pillAll,
        child: SizedBox(
          height: 36,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, color: fg, size: 14),
              const SizedBox(width: 5),
              Flexible(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontFamily: AppTextStyles.bodyFont,
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: fg,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Thumbs-down: "not for me". The product is never recommended again and
/// repeated misses teach the ranking what to avoid (spec §23.15). Undo-able.
class _NotForMeButton extends ConsumerWidget {
  const _NotForMeButton({required this.product, required this.active});

  final ProductRecommendation product;
  final bool active;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final feedback = ref.read(feedbackActionsProvider);
    return Semantics(
      button: true,
      toggled: active,
      label: active ? 'Marked not for me. Tap to undo' : 'Not for me',
      child: Tooltip(
        message: active ? 'Undo "not for me"' : 'Not for me',
        child: GestureDetector(
          onTap: () async {
            HapticFeedback.lightImpact();
            if (active) {
              await feedback.undoNotForMe(product);
              return;
            }
            await feedback.notForMe(product);
            if (!context.mounted) return;
            ScaffoldMessenger.of(context)
              ..hideCurrentSnackBar()
              ..showSnackBar(
                SnackBar(
                  content: const Text(
                    "Got it, not for you. It won't be shown again.",
                  ),
                  duration: const Duration(seconds: 4),
                  action: SnackBarAction(
                    label: 'Undo',
                    onPressed: () => feedback.undoNotForMe(product),
                  ),
                ),
              );
          },
          child: AnimatedContainer(
            duration: AppDurations.base,
            width: 36,
            height: 32,
            decoration: BoxDecoration(
              color: active
                  ? context.cs.onSurfaceVariant.withValues(alpha: 0.16)
                  : Colors.transparent,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(
                color: active
                    ? context.cs.onSurfaceVariant
                    : context.cs.outlineVariant,
                width: 1.2,
              ),
            ),
            child: Icon(
              active ? Icons.thumb_down_rounded : Icons.thumb_down_outlined,
              size: 15,
              color: active
                  ? context.cs.onSurface
                  : context.cs.onSurfaceVariant,
            ),
          ),
        ),
      ),
    );
  }
}
