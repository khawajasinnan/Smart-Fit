import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';
import 'package:smartfit/features/scoring/providers/look_score_provider.dart';
import 'package:smartfit/features/hairstyle/data/hairstyle_api_service.dart';
import 'package:smartfit/features/hairstyle/providers/hairstyle_provider.dart';
import 'dart:async';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/errors/failure.dart';
import 'package:smartfit/core/network/network_providers.dart';
import 'package:smartfit/core/providers/supabase_provider.dart';
import 'package:smartfit/core/router/route_paths.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/core/utils/image_saver.dart';
import 'package:smartfit/core/utils/store_link.dart';
import 'package:smartfit/features/profile/providers/profile_provider.dart';
import 'package:smartfit/features/recommendation/data/models/product_recommendation_model.dart';
import 'package:smartfit/features/tryon/data/tryon_api_service.dart';
import 'package:smartfit/features/tryon/data/tryon_models.dart';
import 'package:smartfit/features/tryon/providers/saved_tryons_provider.dart';
import 'package:smartfit/features/tryon/providers/spin3d_provider.dart';
import 'package:smartfit/features/tryon/providers/tryon_provider.dart';
import 'package:smartfit/features/tryon/widgets/turntable_viewer.dart';
import 'package:smartfit/features/wardrobe/providers/wardrobe_provider.dart';
import 'package:smartfit/shared_widgets/notice_banner.dart';
import 'package:smartfit/shared_widgets/photo_notice.dart';
import 'package:smartfit/shared_widgets/safe_network_image.dart';
import 'package:smartfit/shared_widgets/sf_button.dart';
import 'package:smartfit/shared_widgets/sf_glass_card.dart';
import 'package:smartfit/shared_widgets/sf_loader.dart';
import 'package:smartfit/shared_widgets/sf_scaffold.dart';

/// Opens the Try-On tab with [product] selected (used by "Try on" buttons):
/// the user lands straight on step 2, "Your photo".
void openTryOn(BuildContext context, WidgetRef ref, ProductRecommendation product) {
  ref.read(tryOnControllerProvider.notifier).selectProduct(product);
  context.go(RoutePaths.tryOn);
}

/// Virtual try-on (SRDS SFR-026..028, SF-UC-06) in three clear steps:
///   1. Clothes: a product from the wardrobe / chat, or a photo of your own clothes.
///   2. Your photo: one front photo (quick), or four photos for the 360° view.
///   3. Result: the 2D try-on, or a drag-to-spin 360° view of the four sides.
class TryOnScreen extends ConsumerWidget {
  const TryOnScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(tryOnControllerProvider);
    final body = switch (state.phase) {
      TryOnPhase.setup => state.hasGarment ? _PhotoStep(state: state) : _ClothesStep(state: state),
      TryOnPhase.running => _RunningView(state: state),
      TryOnPhase.result => _ResultView(state: state),
      TryOnPhase.unavailable => _UnavailableView(state: state),
      TryOnPhase.error => _ErrorView(state: state),
    };
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return SFScaffold(
      body: Column(
        children: [
          _Header(step: state.step),
          Expanded(
            child: AnimatedSwitcher(
              duration: reduceMotion ? Duration.zero : const Duration(milliseconds: 320),
              switchInCurve: Curves.easeOutCubic,
              switchOutCurve: Curves.easeInCubic,
              transitionBuilder: (child, animation) => FadeTransition(
                opacity: animation,
                child: SlideTransition(
                  position: Tween(begin: const Offset(0.04, 0), end: Offset.zero).animate(animation),
                  child: child,
                ),
              ),
              child: KeyedSubtree(key: ValueKey('${state.phase}-${_garmentKey(state)}'), child: body),
            ),
          ),
        ],
      ),
    );
  }
}

String _garmentKey(TryOnState s) => s.product?.key ?? (s.ownGarment == null ? 'none' : 'own-${s.ownGarment.hashCode}');

/// Space the floating bottom navigation bar takes (the shell uses extendBody).
double _navSpace(BuildContext context) => MediaQuery.paddingOf(context).bottom;

// ── header with the three steps ──────────────────────────────────────────────

class _Header extends StatelessWidget {
  const _Header({required this.step});

  final int step;

  static const _labels = ['Clothes', 'Your photo', 'Result'];

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text('Virtual Try-On', style: AppTextStyles.headlineMd.copyWith(fontWeight: FontWeight.w700)),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(gradient: context.sf.brandGradient, borderRadius: BorderRadius.circular(20)),
                child: Text(
                  '2D · 360°',
                  style: AppTextStyles.labelSm.copyWith(
                    color: context.sf.onBrand,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Semantics(
            label: 'Step $step of 3: ${_labels[step - 1]}',
            excludeSemantics: true,
            child: Row(
              children: [
                for (var i = 1; i <= 3; i++) ...[
                  if (i > 1)
                    Expanded(
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 300),
                        height: 2,
                        margin: const EdgeInsets.symmetric(horizontal: 6),
                        decoration: BoxDecoration(
                          gradient: i <= step ? context.sf.brandGradient : null,
                          color: i <= step ? null : context.cs.outlineVariant.withValues(alpha: 0.5),
                          borderRadius: BorderRadius.circular(2),
                        ),
                      ),
                    ),
                  _StepDot(number: i, label: _labels[i - 1], state: i < step ? 1 : (i == step ? 0 : -1)),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _StepDot extends StatelessWidget {
  const _StepDot({required this.number, required this.label, required this.state});

  final int number;
  final String label;

  /// 1 done, 0 current, -1 upcoming.
  final int state;

  @override
  Widget build(BuildContext context) {
    final active = state >= 0;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        AnimatedContainer(
          duration: const Duration(milliseconds: 300),
          width: 26,
          height: 26,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            gradient: active ? context.sf.brandGradient : null,
            color: active ? null : context.cs.surfaceContainerHigh,
          ),
          child: state == 1
              ? Icon(Icons.check_rounded, size: 16, color: context.sf.onBrand)
              : Text(
                  '$number',
                  style: AppTextStyles.labelSm.copyWith(
                    fontWeight: FontWeight.w700,
                    color: active ? context.sf.onBrand : context.cs.onSurfaceVariant,
                  ),
                ),
        ),
        const SizedBox(width: 6),
        Text(
          label,
          style: AppTextStyles.labelSm.copyWith(
            fontWeight: state == 0 ? FontWeight.w700 : FontWeight.w500,
            color: state == 0 ? context.cs.onSurface : context.cs.onSurfaceVariant,
          ),
        ),
      ],
    );
  }
}

// ── step 1: choose the clothes ───────────────────────────────────────────────

class _ClothesStep extends ConsumerStatefulWidget {
  const _ClothesStep({required this.state});

  final TryOnState state;

  @override
  ConsumerState<_ClothesStep> createState() => _ClothesStepState();
}

class _ClothesStepState extends ConsumerState<_ClothesStep> {
  /// A clothes photo picked but not confirmed yet (needs its type).
  Uint8List? _pending;
  GarmentType? _type;
  final _name = TextEditingController();
  final _chest = TextEditingController();
  final _waist = TextEditingController();
  bool _inches = false;

  @override
  void initState() {
    super.initState();
    final debug = debugPickedClothes;
    if (debug != null) {
      _pending = debug.$1;
      _type = debug.$2;
    }
    _chest.addListener(_changed);
    _waist.addListener(_changed);
  }

  void _changed() => setState(() {});

  @override
  void dispose() {
    _name.dispose();
    _chest.dispose();
    _waist.dispose();
    super.dispose();
  }

  Future<void> _pickClothes(ImageSource source) async {
    final bytes = await _pickImage(context, source);
    if (bytes != null && mounted) setState(() => _pending = bytes);
  }

  /// The typed width in cm, or null when empty / not a number / out of range.
  double? _cm(TextEditingController c) => flatWidthCm(c.text, inches: _inches);

  /// What's still missing before "Next" (null = ready).
  String? get _missing {
    final type = _type;
    if (type == null) return 'Choose what it is';
    if (type.needsChest && _cm(_chest) == null) return 'Enter the chest width';
    if (type.needsWaist && _cm(_waist) == null) return 'Enter the waist width';
    return null;
  }

  void _confirm() {
    final bytes = _pending;
    final type = _type;
    if (bytes == null || type == null || _missing != null) return;
    ref
        .read(tryOnControllerProvider.notifier)
        .selectOwnGarment(bytes, type, name: _name.text, chestWidthCm: _cm(_chest), waistWidthCm: _cm(_waist));
  }

  @override
  Widget build(BuildContext context) {
    final saved = ref.watch(wardrobeNotifierProvider);
    final failure = widget.state.failure;
    return ListView(
      padding: EdgeInsets.fromLTRB(20, 4, 20, _navSpace(context) + 24),
      children: [
        Text('What would you like to try on?', style: AppTextStyles.titleLg.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        Text(
          'Upload a photo of your own clothes, or pick something from your wardrobe.',
          style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant, height: 1.4),
        ),
        if (failure is TryOnPhotoFailure && failure.angle == 'garment') ...[
          const SizedBox(height: 12),
          NoticeBanner(tone: NoticeTone.error, title: 'Please use another clothes photo', message: failure.message),
        ],
        // the user's saved try-ons, on any phone (29 Nov 2026)
        const SizedBox(height: 16),
        const _SavedTryOnsStrip(),
        const SizedBox(height: 16),
        AnimatedSize(
          duration: const Duration(milliseconds: 260),
          curve: Curves.easeOutCubic,
          alignment: Alignment.topCenter,
          child: _pending == null
              ? _UploadClothesCard(onPick: _pickClothes)
              : _ConfirmClothes(
                  bytes: _pending!,
                  type: _type,
                  name: _name,
                  chest: _chest,
                  waist: _waist,
                  inches: _inches,
                  onInches: (v) => setState(() => _inches = v),
                  missing: _missing,
                  onType: (t) => setState(() => _type = t),
                  onRetake: () => setState(() {
                    _pending = null;
                    _type = null;
                  }),
                  onConfirm: _missing == null ? _confirm : null,
                ),
        ),
        const SizedBox(height: 26),
        Row(
          children: [
            Expanded(
              child: Text('From your wardrobe', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
            ),
            TextButton.icon(
              onPressed: () => context.go(RoutePaths.chat),
              icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
              label: ValueListenableBuilder<Stylist>(  // Zeno or Aiza, as it changes
                valueListenable: StylistChoice.current,
                builder: (_, s, _) => Text('Ask ${s.displayName}'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        if (saved.isEmpty)
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(color: context.cs.surfaceContainerLow, borderRadius: BorderRadius.circular(20)),
            child: Row(
              children: [
                Icon(Icons.checkroom_rounded, color: context.cs.primary, size: 30),
                const SizedBox(width: 14),
                Expanded(
                  child: Text(
                    'Nothing saved yet. Tap "Try on" on any product your stylist shows you, or save items to your wardrobe '
                    'to see them here.',
                    style: AppTextStyles.bodySm.copyWith(height: 1.4),
                  ),
                ),
              ],
            ),
          )
        else
          GridView.builder(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              mainAxisSpacing: 12,
              crossAxisSpacing: 12,
              childAspectRatio: 0.68,
            ),
            itemCount: saved.length,
            itemBuilder: (context, i) =>
                _ProductTile(product: saved[i].product).animate().fadeIn(delay: (30 * i).ms, duration: 260.ms),
          ),
      ],
    );
  }
}

class _UploadClothesCard extends StatelessWidget {
  const _UploadClothesCard({required this.onPick});

  final void Function(ImageSource source) onPick;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [context.cs.primary.withValues(alpha: 0.12), context.cs.tertiary.withValues(alpha: 0.10)],
        ),
        border: Border.all(color: context.cs.primary.withValues(alpha: 0.25)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(gradient: context.sf.brandGradient, borderRadius: BorderRadius.circular(14)),
                child: Icon(Icons.add_photo_alternate_rounded, color: context.sf.onBrand),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Your own clothes', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
                    Text(
                      'A clear photo of one item, laid flat or on a hanger.',
                      style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _PillButton(
                  icon: Icons.photo_library_rounded,
                  label: 'Upload photo',
                  filled: true,
                  onTap: () => onPick(ImageSource.gallery),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _PillButton(
                  icon: Icons.photo_camera_rounded,
                  label: 'Take photo',
                  onTap: () => onPick(ImageSource.camera),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// "52" (or "20.5" in inches) -> cm, or null when empty, not a number or out
/// of the accepted range (the server checks the same range).
@visibleForTesting
double? flatWidthCm(String text, {required bool inches}) {
  final value = double.tryParse(text.trim().replaceAll(',', '.'));
  if (value == null) return null;
  final cm = inches ? value * 2.54 : value;
  if (cm < kMinFlatWidthCm || cm > kMaxFlatWidthCm) return null;
  return double.parse(cm.toStringAsFixed(1));
}

class _ConfirmClothes extends StatelessWidget {
  const _ConfirmClothes({
    required this.bytes,
    required this.type,
    required this.name,
    required this.chest,
    required this.waist,
    required this.inches,
    required this.onInches,
    required this.missing,
    required this.onType,
    required this.onRetake,
    required this.onConfirm,
  });

  final Uint8List bytes;
  final GarmentType? type;
  final TextEditingController name;
  final TextEditingController chest;
  final TextEditingController waist;
  final bool inches;
  final ValueChanged<bool> onInches;
  final String? missing;
  final ValueChanged<GarmentType> onType;
  final VoidCallback onRetake;
  final VoidCallback? onConfirm;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.cs.surfaceContainerLow,
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: context.cs.primary.withValues(alpha: 0.35), width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(16),
                child: Image.memory(bytes, width: 92, height: 122, fit: BoxFit.cover),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('What is it?', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 2),
                    Text(
                      'This tells the AI which part of your outfit to change.',
                      style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant, height: 1.35),
                    ),
                    const SizedBox(height: 6),
                    TextButton.icon(
                      onPressed: onRetake,
                      icon: const Icon(Icons.refresh_rounded, size: 18),
                      label: const Text('Use another photo'),
                      style: TextButton.styleFrom(padding: EdgeInsets.zero, visualDensity: VisualDensity.compact),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          for (final t in GarmentType.values) ...[
            _ChoiceCard(
              selected: type == t,
              icon: switch (t) {
                GarmentType.upper => Icons.dry_cleaning_rounded,
                GarmentType.lower => Icons.straighten_rounded,
                GarmentType.dress => Icons.woman_rounded,
              },
              title: t.label,
              subtitle: t.examples,
              onTap: () => onType(t),
            ),
            const SizedBox(height: 8),
          ],
          if (type != null) ...[
            const SizedBox(height: 6),
            _MeasureClothes(type: type!, chest: chest, waist: waist, inches: inches, onInches: onInches),
          ],
          const SizedBox(height: 10),
          TextField(
            controller: name,
            maxLength: 60,
            textInputAction: TextInputAction.done,
            decoration: const InputDecoration(
              labelText: 'Name it (optional)',
              hintText: 'e.g. white cotton kurta',
              counterText: '',
            ),
          ),
          const SizedBox(height: 14),
          SFButton(
            label: missing ?? 'Next: your photo',
            trailingIcon: missing == null ? Icons.arrow_forward_rounded : null,
            onPressed: onConfirm,
          ),
        ],
      ),
    );
  }
}

/// The garment's size, measured flat with a tape: the server compares it with
/// the user's profile measurements and reports small / big (the try-on still runs).
class _MeasureClothes extends StatelessWidget {
  const _MeasureClothes({
    required this.type,
    required this.chest,
    required this.waist,
    required this.inches,
    required this.onInches,
  });

  final GarmentType type;
  final TextEditingController chest;
  final TextEditingController waist;
  final bool inches;
  final ValueChanged<bool> onInches;

  @override
  Widget build(BuildContext context) {
    final unit = inches ? 'in' : 'cm';
    Widget field(TextEditingController c, String label, String help) {
      final filled = c.text.trim().isNotEmpty;
      final ok = flatWidthCm(c.text, inches: inches) != null;
      return TextField(
        controller: c,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        textInputAction: TextInputAction.next,
        decoration: InputDecoration(
          labelText: label,
          helperText: help,
          suffixText: unit,
          errorText: filled && !ok
              ? (inches
                    ? 'Between 6 and 47 in'
                    : 'Between ${kMinFlatWidthCm.toInt()} and ${kMaxFlatWidthCm.toInt()} cm')
              : null,
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
      decoration: BoxDecoration(
        color: context.cs.primary.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(Icons.straighten_rounded, color: context.cs.primary, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text('Its size', style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w700)),
              ),
              SegmentedButton<bool>(
                showSelectedIcon: false,
                style: const ButtonStyle(visualDensity: VisualDensity.compact),
                segments: const [
                  ButtonSegment(value: false, label: Text('cm')),
                  ButtonSegment(value: true, label: Text('in')),
                ],
                selected: {inches},
                onSelectionChanged: (s) => onInches(s.first),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Lay it flat and measure straight across with a tape. We compare it with the measurements in '
            "your profile and tell you if it's small or big.",
            style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant, height: 1.35),
          ),
          if (type.needsChest) ...[
            const SizedBox(height: 10),
            field(chest, 'Chest width', 'Armpit to armpit, front side only'),
          ],
          if (type.needsWaist) ...[
            const SizedBox(height: 10),
            field(waist, 'Waist width', 'Waistband, edge to edge, not stretched'),
          ],
        ],
      ),
    );
  }
}

class _ChoiceCard extends StatelessWidget {
  const _ChoiceCard({
    required this.selected,
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final bool selected;
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final cs = context.cs;
    return Semantics(
      selected: selected,
      button: true,
      child: Material(
        color: selected ? cs.primary.withValues(alpha: 0.10) : cs.surface.withValues(alpha: 0.6),
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: onTap,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 200),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              border: Border.all(
                color: selected ? cs.primary : cs.outlineVariant.withValues(alpha: 0.5),
                width: selected ? 1.6 : 1,
              ),
            ),
            child: Row(
              children: [
                Icon(icon, color: selected ? cs.primary : cs.onSurfaceVariant),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(title, style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w700)),
                      Text(subtitle, style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant)),
                    ],
                  ),
                ),
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 200),
                  child: selected
                      ? Icon(Icons.check_circle_rounded, key: const ValueKey(true), color: cs.primary)
                      : Icon(Icons.circle_outlined, key: const ValueKey(false), color: cs.outlineVariant),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ProductTile extends ConsumerWidget {
  const _ProductTile({required this.product});

  final ProductRecommendation product;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Material(
      color: context.cs.surfaceContainerLow,
      borderRadius: BorderRadius.circular(20),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => ref.read(tryOnControllerProvider.notifier).selectProduct(product),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Stack(
                fit: StackFit.expand,
                children: [
                  SafeNetworkImage(imageUrl: product.imageUrl ?? ''),
                  if (product.hasTryOn)
                    Positioned(
                      top: 8,
                      left: 8,
                      child: ActionChip(
                        avatar: const Icon(Icons.threesixty_rounded, size: 16),
                        label: const Text('Saved try-on'),
                        visualDensity: VisualDensity.compact,
                        onPressed: () => showSavedTryOn(context, ref, product),
                      ),
                    ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(10, 8, 10, 10),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    product.brand,
                    style: AppTextStyles.labelSm.copyWith(color: context.cs.primary, fontWeight: FontWeight.w700),
                  ),
                  Text(product.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: AppTextStyles.bodySm),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A try-on saved in the wardrobe: fresh signed links, then the 360° view.
Future<void> showSavedTryOn(BuildContext context, WidgetRef ref, ProductRecommendation product) async {
  final api = ref.read(tryOnApiServiceProvider);
  final ordered = [
    for (final a in TryOnAngle.values)
      if (product.tryOnPaths[a.id] != null) a,
  ];
  await showModalBottomSheet<void>(
    useRootNavigator: true, // above the floating navbar
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (sheetContext) => FractionallySizedBox(
      heightFactor: 0.9,
      child: FutureBuilder<Map<String, String>>(
        future: api.sign([for (final a in ordered) product.tryOnPaths[a.id]!]),
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: SFLoader(label: 'Opening your try-on…'));
          }
          final urls = snap.data ?? const {};
          final frames = [
            for (final a in ordered)
              if (urls[product.tryOnPaths[a.id]] != null)
                TurntableFrame(image: _remote(urls[product.tryOnPaths[a.id]]!), label: a.label),
          ];
          if (frames.isEmpty) {
            return const _CenteredMessage(
              icon: Icons.image_not_supported_outlined,
              title: "Couldn't open this try-on",
              message: 'It may have been removed. You can try the item on again.',
            );
          }
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
            children: [
              Text(product.title, style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 12),
              TurntableViewer(frames: frames),
              const SizedBox(height: 16),
              _DownloadButton(
                urls: {
                  for (final a in ordered)
                    if (urls[product.tryOnPaths[a.id]] != null) a: urls[product.tryOnPaths[a.id]]!,
                },
              ),
            ],
          );
        },
      ),
    ),
  );
}

// ── step 2: the user's photo(s) ──────────────────────────────────────────────

class _PhotoStep extends ConsumerWidget {
  const _PhotoStep({required this.state});

  final TryOnState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final controller = ref.read(tryOnControllerProvider.notifier);
    final photoFailure = state.failure is TryOnPhotoFailure ? state.failure as TryOnPhotoFailure : null;
    final missing = state.missingPhotos;

    return Column(
      children: [
        Expanded(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
            children: [
              _GarmentSummary(state: state, onChange: controller.clearProduct),
              const SizedBox(height: 18),
              // one photo; the 360° turn is made from the finished try-on as a 3D model (2 Dec 2026, the
              // user: no four photos)
              Text('Your photo', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 4),
              Text('One photo, head to feet. After the try-on you can turn it all the way round in 3D.',
                  style: AppTextStyles.bodySm.copyWith(color: context.sf.textMuted)),
              if (photoFailure != null && photoFailure.angle != 'garment') ...[
                const SizedBox(height: 14),
                NoticeBanner(tone: NoticeTone.error, title: 'Please retake a photo', message: photoFailure.message),
              ],
              const SizedBox(height: 18),
              _OnePhoto(
                key: const ValueKey('one'),
                bytes: state.photos[TryOnAngle.front],
                highlighted: photoFailure?.angle == TryOnAngle.front.id,
              ),
              const SizedBox(height: 14),
              const _TipsCard(),
            ],
          ),
        ),
        _BottomBar(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              SFButton(
                label: missing == 0
                    ? (state.spin360 ? 'Create my 360° try-on' : 'Create my try-on')
                    : (state.spin360 ? 'Add $missing more photo${missing == 1 ? '' : 's'}' : 'Add your photo first'),
                icon: Icons.checkroom_rounded,
                onPressed: state.readyToStart ? controller.start : null,
              ),
              const SizedBox(height: 6),
              Text(
                'Private: your photos are used only for this try-on.',
                textAlign: TextAlign.center,
                style: AppTextStyles.labelSm.copyWith(color: context.cs.onSurfaceVariant),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

/// Sticky action area above the floating navigation bar.
class _BottomBar extends StatelessWidget {
  const _BottomBar({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: EdgeInsets.fromLTRB(20, 12, 20, _navSpace(context) + 10),
      decoration: BoxDecoration(
        color: Theme.of(context).scaffoldBackgroundColor.withValues(alpha: 0.94),
        border: Border(top: BorderSide(color: context.cs.outlineVariant.withValues(alpha: 0.35))),
      ),
      child: child,
    );
  }
}

class _GarmentSummary extends StatelessWidget {
  const _GarmentSummary({required this.state, this.onChange});

  final TryOnState state;
  final VoidCallback? onChange;

  @override
  Widget build(BuildContext context) {
    final product = state.product;
    final own = state.ownGarment;
    final Widget thumb = product != null
        ? SafeNetworkImage(
            imageUrl: product.imageUrl ?? '',
            width: 60,
            height: 78,
            borderRadius: BorderRadius.circular(14),
          )
        : ClipRRect(
            borderRadius: BorderRadius.circular(14),
            child: Image.memory(own!.bytes, width: 60, height: 78, fit: BoxFit.cover),
          );
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: context.cs.surfaceContainerLow,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: context.cs.outlineVariant.withValues(alpha: 0.4)),
      ),
      child: Row(
        children: [
          thumb,
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  product != null ? product.brand : 'Your clothes · ${own!.type.label}',
                  style: AppTextStyles.labelSm.copyWith(color: context.cs.primary, fontWeight: FontWeight.w700),
                ),
                Text(
                  product?.title ?? own!.title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w600),
                ),
                if (product != null) ...[
                  const SizedBox(height: 2),
                  Text(product.formattedPrice, style: AppTextStyles.bodySm),
                ],
              ],
            ),
          ),
          if (onChange != null) TextButton(onPressed: onChange, child: const Text('Change')),
        ],
      ),
    );
  }
}

/// Quick mode: one big front photo with the three ways to add it.
class _OnePhoto extends ConsumerWidget {
  const _OnePhoto({super.key, required this.bytes, this.highlighted = false});

  final Uint8List? bytes;
  final bool highlighted;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    const angle = TryOnAngle.front;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Center(
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 260),
            curve: Curves.easeOutCubic,
            // Small while empty so the add buttons stay on screen; bigger once there's a photo to check.
            constraints: BoxConstraints(maxWidth: bytes == null ? 165 : 210),
            child: AspectRatio(
              aspectRatio: 3 / 4,
              child: _PhotoFrame(
                bytes: bytes,
                label: 'Your full-body photo',
                hint: 'Facing the camera, head to knees.',
                highlighted: highlighted,
                onTap: () => _showPhotoSheet(context, ref, angle),
                onRemove: () => ref.read(tryOnControllerProvider.notifier).removePhoto(angle),
              ),
            ),
          ),
        ),
        const SizedBox(height: 12),
        if (bytes != null)
          Text(
            'Looks good? Tap the photo to change it.',
            textAlign: TextAlign.center,
            style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
          )
        else
          Row(
            children: [
              Expanded(
                child: _PillButton(
                  icon: Icons.photo_camera_rounded,
                  label: 'Camera',
                  filled: true,
                  onTap: () => _addPhoto(context, ref, angle, ImageSource.camera),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _PillButton(
                  icon: Icons.photo_library_rounded,
                  label: 'Gallery',
                  onTap: () => _addPhoto(context, ref, angle, ImageSource.gallery),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: _PillButton(
                  icon: Icons.account_circle_rounded,
                  label: 'Profile',
                  onTap: () => _useProfilePhoto(context, ref, angle),
                ),
              ),
            ],
          ),
      ],
    );
  }
}

class _PhotoFrame extends StatelessWidget {
  const _PhotoFrame({
    required this.bytes,
    required this.label,
    required this.hint,
    required this.onTap,
    required this.onRemove,
    this.highlighted = false,
  });

  final Uint8List? bytes;
  final String label;
  final String hint;
  final bool highlighted;
  final VoidCallback onTap;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    final cs = context.cs;
    final border = highlighted ? cs.error : (bytes != null ? cs.primary.withValues(alpha: 0.6) : cs.outlineVariant);
    // "Front" -> "Front photo"; "Your full-body photo" stays as it is (was "Add Your full-body photo photo")
    final what = label.toLowerCase().endsWith('photo') ? label : '$label photo';
    return Semantics(
      button: true,
      label: bytes == null ? 'Add ${what[0].toLowerCase()}${what.substring(1)}' : '$what added. Tap to replace.',
      child: Material(
        color: cs.surfaceContainerLow,
        borderRadius: BorderRadius.circular(22),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 220),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(22),
              border: Border.all(color: border, width: highlighted ? 2.2 : 1.4),
            ),
            child: bytes != null
                ? Stack(
                    fit: StackFit.expand,
                    children: [
                      Image.memory(bytes!, fit: BoxFit.cover, gaplessPlayback: true),
                      Positioned(
                        left: 8,
                        bottom: 8,
                        child: _Badge(text: label, icon: Icons.check_circle_rounded),
                      ),
                      Positioned(
                        top: 4,
                        right: 4,
                        child: IconButton.filledTonal(
                          tooltip: 'Remove $label photo',
                          onPressed: onRemove,
                          icon: const Icon(Icons.close_rounded, size: 18),
                        ),
                      ),
                    ],
                  ).animate().fadeIn(duration: 220.ms)
                : Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Container(
                          width: 64,
                          height: 64,
                          decoration: BoxDecoration(color: cs.primary.withValues(alpha: 0.10), shape: BoxShape.circle),
                          child: Icon(Icons.accessibility_new_rounded, color: cs.primary, size: 34),
                        ),
                        const SizedBox(height: 12),
                        Text(
                          label,
                          textAlign: TextAlign.center,
                          style: AppTextStyles.titleMd.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Flexible(
                          child: Text(
                            hint,
                            textAlign: TextAlign.center,
                            maxLines: 4,
                            overflow: TextOverflow.ellipsis,
                            style: AppTextStyles.labelSm.copyWith(color: cs.onSurfaceVariant, height: 1.3),
                          ),
                        ),
                        const SizedBox(height: 10),
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.add_circle_rounded, size: 16, color: cs.primary),
                            const SizedBox(width: 4),
                            Text(
                              'Tap to add',
                              style: AppTextStyles.labelSm.copyWith(color: cs.primary, fontWeight: FontWeight.w700),
                            ),
                          ],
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

/// Camera / gallery / profile photo for one side.
Future<void> _showPhotoSheet(BuildContext context, WidgetRef ref, TryOnAngle angle) async {
  await showModalBottomSheet<void>(
    useRootNavigator: true, // above the floating navbar
    context: context,
    showDragHandle: true,
    builder: (sheet) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('${angle.label} photo', style: AppTextStyles.titleLg.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text(angle.instruction, style: AppTextStyles.bodySm.copyWith(color: sheet.cs.onSurfaceVariant)),
            const SizedBox(height: 16),
            ListTile(
              leading: const Icon(Icons.photo_camera_rounded),
              title: const Text('Take a photo'),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
              onTap: () {
                Navigator.of(sheet).pop();
                _addPhoto(context, ref, angle, ImageSource.camera);
              },
            ),
            ListTile(
              leading: const Icon(Icons.photo_library_rounded),
              title: const Text('Choose from gallery'),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
              onTap: () {
                Navigator.of(sheet).pop();
                _addPhoto(context, ref, angle, ImageSource.gallery);
              },
            ),
            if (angle == TryOnAngle.front)
              ListTile(
                leading: const Icon(Icons.account_circle_rounded),
                title: const Text('Use my profile photo'),
                subtitle: const Text('Best if it shows your whole body'),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                onTap: () {
                  Navigator.of(sheet).pop();
                  _useProfilePhoto(context, ref, angle);
                },
              ),
          ],
        ),
      ),
    ),
  );
}

Future<Uint8List?> _pickImage(BuildContext context, ImageSource source) async {
  try {
    final file = await ImagePicker().pickImage(
      source: source,
      // 21 Nov 2026: the try-on keeps the person at full resolution (up to 1536x2048), so the
      // photo is sent at up to 2400 px instead of 1600
      maxWidth: 2400,
      maxHeight: 2400,
      imageQuality: 90,
      preferredCameraDevice: CameraDevice.rear,
    );
    if (file == null) return null;
    return await file.readAsBytes();
  } catch (_) {
    if (context.mounted) _snack(context, "Couldn't open the ${source == ImageSource.camera ? 'camera' : 'gallery'}.");
    return null;
  }
}

Future<void> _addPhoto(BuildContext context, WidgetRef ref, TryOnAngle angle, ImageSource source) async {
  // what makes a good photo, before the camera or gallery opens (24 Nov 2026)
  if (!await showPhotoNotice(context, kind: PhotoNoticeKind.tryOn) || !context.mounted) return;
  final bytes = await _pickImage(context, source);
  if (bytes != null) ref.read(tryOnControllerProvider.notifier).setPhoto(angle, bytes);
}

/// SFR-017: reuse the profile photo instead of uploading a new one.
Future<void> _useProfilePhoto(BuildContext context, WidgetRef ref, TryOnAngle angle) async {
  final uid = ref.read(currentUserProvider)?.id;
  final url = uid == null ? null : ref.read(profileNotifierProvider(uid)).valueOrNull?.photoUrl;
  if (url == null || url.trim().isEmpty) {
    _snack(context, 'You have no profile photo yet. Use the camera or gallery instead.');
    return;
  }
  try {
    final res = await ref
        .read(externalDioProvider)
        .get<List<int>>(url, options: Options(responseType: ResponseType.bytes));
    final data = res.data;
    if (data == null || data.isEmpty) throw StateError('empty');
    ref.read(tryOnControllerProvider.notifier).setPhoto(angle, Uint8List.fromList(data));
    if (context.mounted) _snack(context, 'Using your profile photo. A full-body photo gives the best result.');
  } catch (_) {
    if (context.mounted) _snack(context, "Couldn't load your profile photo. Please use the camera instead.");
  }
}

class _PillButton extends StatelessWidget {
  const _PillButton({required this.icon, required this.label, required this.onTap, this.filled = false});

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool filled;

  @override
  Widget build(BuildContext context) {
    final style = ButtonStyle(
      visualDensity: VisualDensity.standard,
      padding: const WidgetStatePropertyAll(EdgeInsets.symmetric(horizontal: 10, vertical: 12)),
      shape: const WidgetStatePropertyAll(StadiumBorder()),
    );
    final child = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 18),
        const SizedBox(width: 6),
        Flexible(child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis)),
      ],
    );
    return filled
        ? FilledButton(onPressed: onTap, style: style, child: child)
        : OutlinedButton(onPressed: onTap, style: style, child: child);
  }
}

class _TipsCard extends StatelessWidget {
  const _TipsCard();

  @override
  Widget build(BuildContext context) {
    const tips = [
      (Icons.accessibility_new_rounded, 'Full body, head to knees at least, standing straight.'),
      (Icons.wb_sunny_rounded, 'Plain wall, good light, only you in the photo.'),
      (Icons.checkroom_rounded, 'Fitted clothes work best; take off jackets and bags.'),
      (Icons.timer_rounded, 'For the sides and back, ask a friend or use the phone timer.'),
    ];
    return Container(
      decoration: BoxDecoration(
        color: context.cs.primary.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          shape: const RoundedRectangleBorder(),
          collapsedShape: const RoundedRectangleBorder(),
          leading: Icon(Icons.tips_and_updates_rounded, color: context.cs.primary),
          title: Text('Tips for a great result', style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w700)),
          childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
          children: [
            for (final (icon, text) in tips)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(icon, size: 18, color: context.cs.onSurfaceVariant),
                    const SizedBox(width: 10),
                    Expanded(child: Text(text, style: AppTextStyles.bodySm.copyWith(height: 1.35))),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

// ── step 3a: creating ────────────────────────────────────────────────────────

class _RunningView extends StatefulWidget {
  const _RunningView({required this.state});

  final TryOnState state;

  @override
  State<_RunningView> createState() => _RunningViewState();
}

class _RunningViewState extends State<_RunningView> {
  static const _lines = [
    'Finding your pose…',
    'Fitting the garment to your shape…',
    'Matching the fabric and the light…',
    'Checking the drape from every side…',
    'Adding the finishing touches…',
  ];
  int _line = 0;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 4), (_) => setState(() => _line = (_line + 1) % _lines.length));
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final state = widget.state;
    final job = state.job;
    final views = job?.views ?? const <TryOnView>[];
    final estimate = job?.estimatedSeconds ?? 0;
    final front = state.photos[TryOnAngle.front];
    return ListView(
      padding: EdgeInsets.fromLTRB(24, 12, 24, _navSpace(context) + 24),
      children: [
        // garment + you = try-on
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            _RoundThumb(child: _garmentImage(state, 84, 112)),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14),
              child: Icon(Icons.add_rounded, color: context.cs.onSurfaceVariant),
            ),
            _RoundThumb(
              child: front == null
                  ? const SizedBox(width: 84, height: 112)
                  : Image.memory(front, width: 84, height: 112, fit: BoxFit.cover),
            ),
          ],
        ).animate().fadeIn(duration: 300.ms),
        const SizedBox(height: 26),
        // the cloth-warping step, shown as soon as it's ready (21 Nov 2026)
        if (_fittingOf(views) case final fitting?) ...[
          _FittingPreview(url: fitting),
          const SizedBox(height: 18),
        ] else
          const Center(child: SFLoader(size: 84)),
        const SizedBox(height: 18),
        Text(
          state.spin360 ? 'Creating your 360° try-on' : 'Creating your try-on',
          textAlign: TextAlign.center,
          style: AppTextStyles.headlineSm.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 6),
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 300),
          child: Text(_lines[_line], key: ValueKey(_line), textAlign: TextAlign.center, style: AppTextStyles.bodyMd),
        ),
        const SizedBox(height: 20),
        ClipRRect(
          borderRadius: BorderRadius.circular(99),
          child: TweenAnimationBuilder<double>(
            tween: Tween(end: job?.progress ?? 0.02),
            duration: const Duration(milliseconds: 800),
            builder: (_, v, _) => LinearProgressIndicator(value: v, minHeight: 8),
          ),
        ),
        const SizedBox(height: 8),
        Text(
          job == null
              ? 'Sending your photos securely…'
              : 'Usually about ${(estimate / 60).ceil()} min. The first try-on after a break takes a little longer '
                    'while the AI studio warms up.',
          textAlign: TextAlign.center,
          style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
        ),
        if (views.length > 1) ...[
          const SizedBox(height: 18),
          Wrap(
            alignment: WrapAlignment.center,
            spacing: 8,
            runSpacing: 8,
            children: [for (final v in views) _ViewStatusChip(view: v)],
          ),
        ],
        const SizedBox(height: 20),
        Text(
          "You can look around the app meanwhile. We'll keep working on it.",
          textAlign: TextAlign.center,
          style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
        ),
      ],
    );
  }
}

class _RoundThumb extends StatelessWidget {
  const _RoundThumb({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
        color: context.cs.surfaceContainerLow,
      ),
      clipBehavior: Clip.antiAlias,
      child: child,
    );
  }
}

/// The fitting preview to show: the front view's, else the first one ready.
String? _fittingOf(List<TryOnView> views) {
  final ready = views.where((v) => v.fittingUrl != null).toList();
  if (ready.isEmpty) return null;
  return (ready.where((v) => v.angle == TryOnAngle.front).firstOrNull ?? ready.first).fittingUrl;
}

/// The cloth-warping step while the GPU works: the garment laid over the body outline.
class _FittingPreview extends StatelessWidget {
  const _FittingPreview({required this.url});

  final String url;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Semantics(
          image: true,
          label: 'Fitting preview: your garment laid over your body outline',
          excludeSemantics: true,
          child: ClipRRect(
            borderRadius: BorderRadius.circular(20),
            child: Image(image: _remote(url), height: 280, fit: BoxFit.contain),
          ),
        ),
        const SizedBox(height: 8),
        Text('Fitting your garment', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
        Text(
          'Step 1: the garment is warped to your shape. Next the AI paints it realistically.',
          textAlign: TextAlign.center,
          style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
        ),
      ],
    ).animate().fadeIn(duration: 350.ms);
  }
}

/// "How it was fitted": the store photo, the warped garment on the body, the final try-on.
class _HowItWasFitted extends StatelessWidget {
  const _HowItWasFitted({required this.state, required this.fittingUrl, required this.resultUrl});

  final TryOnState state;
  final String fittingUrl;
  final String resultUrl;

  @override
  Widget build(BuildContext context) {
    Widget step(Widget image, String label) => Expanded(
      child: Column(
        children: [
          ClipRRect(borderRadius: BorderRadius.circular(12), child: SizedBox(height: 120, child: image)),
          const SizedBox(height: 4),
          Text(label, textAlign: TextAlign.center, style: AppTextStyles.labelSm),
        ],
      ),
    );
    final arrow = Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: Icon(Icons.arrow_forward_rounded, size: 18, color: context.cs.onSurfaceVariant),
    );
    return SFGlassCard(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('How it was fitted', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              step(_garmentImage(state, 90, 120), 'Garment'),
              arrow,
              step(Image(image: _remote(fittingUrl), fit: BoxFit.cover), 'Warped to you'),
              arrow,
              step(Image(image: _remote(resultUrl), fit: BoxFit.cover), 'AI try-on'),
            ],
          ),
        ],
      ),
    );
  }
}

Widget _garmentImage(TryOnState state, double w, double h) {
  final own = state.ownGarment;
  if (own != null) return Image.memory(own.bytes, width: w, height: h, fit: BoxFit.cover);
  return SafeNetworkImage(imageUrl: state.product?.imageUrl ?? '', width: w, height: h);
}

class _ViewStatusChip extends StatelessWidget {
  const _ViewStatusChip({required this.view});

  final TryOnView view;

  @override
  Widget build(BuildContext context) {
    final (icon, colour) = switch (view.status) {
      TryOnViewStatus.done => (Icons.check_circle_rounded, Colors.green),
      TryOnViewStatus.failed => (Icons.error_rounded, context.cs.error),
      _ => (Icons.hourglass_top_rounded, context.cs.primary),
    };
    return Chip(
      avatar: Icon(icon, size: 18, color: colour),
      label: Text(view.angle.label),
    );
  }
}

// ── step 3b: the result ──────────────────────────────────────────────────────

class _ResultView extends ConsumerStatefulWidget {
  const _ResultView({required this.state});

  final TryOnState state;

  @override
  ConsumerState<_ResultView> createState() => _ResultViewState();
}

class _ResultViewState extends ConsumerState<_ResultView> {
  bool _showOriginal = false;
  bool _downloading = false;
  bool _lookLoading = false;

  /// "Complete your look" (24 Nov 2026): the front picture of this try-on goes to the Hair tab, which
  /// draws hairstyles on it; the try-on itself is never changed, whatever happens there.
  Future<void> _completeLook(List<TryOnView> done, ProductRecommendation? product) async {
    final front = done.firstWhere((v) => v.angle == TryOnAngle.front, orElse: () => done.first);
    setState(() => _lookLoading = true);
    try {
      final res = await ref
          .read(externalDioProvider)
          .get<List<int>>(front.imageUrl!, options: Options(responseType: ResponseType.bytes));
      final bytes = res.data;
      if (bytes == null || bytes.isEmpty) throw StateError('empty');
      final uid = ref.read(currentUserProvider)?.id;
      final gender = uid == null ? null : ref.read(profileNotifierProvider(uid)).valueOrNull?.gender;
      if (product != null) ref.read(hairstyleOutfitProvider.notifier).state = product;
      ref.read(pendingLookProvider.notifier).state =
          LookRequest(picture: Uint8List.fromList(bytes), gender: catalogGender(gender));
      if (mounted) context.go(RoutePaths.hairstyle);
    } catch (_) {
      if (mounted) _snack(context, "Couldn't open your try-on picture. Please try again.");
    } finally {
      if (mounted) setState(() => _lookLoading = false);
    }
  }

  Future<void> _download(List<TryOnView> views) async {
    setState(() => _downloading = true);
    final error = await downloadTryOnImages(ref, {for (final v in views) v.angle: v.imageUrl!});
    if (!mounted) return;
    setState(() => _downloading = false);
    _snack(context, error ?? 'Saved to $savedImageLocation');
  }

  @override
  Widget build(BuildContext context) {
    final state = widget.state;
    final job = state.job!;
    final product = state.product;
    final controller = ref.read(tryOnControllerProvider.notifier);
    final done = job.finishedViews;
    final failed = job.views.where((v) => v.status == TryOnViewStatus.failed).toList();
    final frames = _showOriginal
        ? [
            for (final v in done)
              if (state.photos[v.angle] != null)
                TurntableFrame(image: MemoryImage(state.photos[v.angle]!), label: v.angle.label),
          ]
        : [for (final v in done) TurntableFrame(image: _remote(v.imageUrl!), label: v.angle.label)];

    return ListView(
      padding: EdgeInsets.fromLTRB(20, 4, 20, _navSpace(context) + 24),
      children: [
        if (job.isTestMode) ...[
          const NoticeBanner(
            tone: NoticeTone.warning,
            title: 'Test mode',
            message: 'The AI studio is not connected, so these are placeholder images, not a real try-on.',
          ),
          const SizedBox(height: 12),
        ],
        Row(
          children: [
            Expanded(
              child: Text(
                done.length > 1 ? 'Your 360° try-on' : 'Your try-on',
                style: AppTextStyles.titleLg.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            SegmentedButton<bool>(
              showSelectedIcon: false,
              style: const ButtonStyle(visualDensity: VisualDensity.compact),
              segments: const [
                ButtonSegment(value: false, label: Text('After')),
                ButtonSegment(value: true, label: Text('Before')),
              ],
              selected: {_showOriginal},
              onSelectionChanged: (s) => setState(() => _showOriginal = s.first),
            ),
          ],
        ),
        const SizedBox(height: 12),
        TurntableViewer(key: ValueKey(_showOriginal), frames: frames).animate().fadeIn(duration: 350.ms),
        if (done.isNotEmpty && !_showOriginal) ...[
          const SizedBox(height: 12),
          Spin3DSection(jobId: job.jobId),
        ],
        for (final v in failed) ...[
          const SizedBox(height: 10),
          NoticeBanner(
            tone: NoticeTone.warning,
            title: '${v.angle.label} side not ready',
            message: v.message ?? 'This side could not be made.',
          ),
        ],
        // what was tried on, as what, and the size (24 Nov 2026)
        if (job.details != null && done.isNotEmpty) ...[
          const SizedBox(height: 12),
          TryOnDetailsCard(details: job.details!),
        ],
        // what in the photo made the AI guess (24 Nov 2026): the reasons come with the result
        if (job.accuracyNotes.isNotEmpty && done.isNotEmpty) ...[
          const SizedBox(height: 12),
          NoticeBanner(
            tone: NoticeTone.warning,
            title: 'Why this picture may be less exact',
            message: job.accuracyNotes.map((n) => '• $n').join('\n'),
          ),
        ],
        if (job.note != null) ...[
          const SizedBox(height: 12),
          NoticeBanner(tone: NoticeTone.info, title: 'About this try-on', message: job.note!),
        ],
        if (job.fit != null) ...[const SizedBox(height: 12), _FitNote(fit: job.fit!)],
        // the cloth-warping step: garment -> fitted to the body -> final (21 Nov 2026)
        if (_fittingOf(done) case final fitting? when done.isNotEmpty) ...[
          const SizedBox(height: 12),
          _HowItWasFitted(state: state, fittingUrl: fitting, resultUrl: done.first.imageUrl!),
        ],
        const SizedBox(height: 12),
        _GarmentSummary(state: state),
        // learning from real users (22 Nov 2026): the shopper's verdict on this try-on
        if (!job.isTestMode && done.isNotEmpty) ...[
          const SizedBox(height: 12),
          _RateTryOn(key: ValueKey(job.jobId), job: job),
        ],
        // "Your outfit is ready!" -> hairstyles on this very picture (24 Nov 2026)
        if (!job.isTestMode && done.isNotEmpty) ...[
          const SizedBox(height: 16),
          _CompleteLookCard(loading: _lookLoading, onPressed: () => _completeLook(done, product)),
        ],
        // keep it in the account (29 Nov 2026): store products and the user's own clothes alike
        if (!job.isTestMode && done.isNotEmpty) ...[
          const SizedBox(height: 16),
          _SaveTryOnButton(job: job, product: product, title: product?.title ?? state.ownGarment?.title ?? 'My try-on'),
        ],
        const SizedBox(height: 10),
        SFButton(
          label: done.length > 1 ? 'Download all ${done.length} images' : 'Download image',
          icon: Icons.download_rounded,
          variant: product == null ? SFButtonVariant.primary : SFButtonVariant.secondary,
          isLoading: _downloading,
          onPressed: job.isTestMode ? null : () => _download(done),
        ),
        const SizedBox(height: 10),
        if (product != null) ...[
          // SFR-032/033: how well this outfit (+ the chosen hairstyle) suits the user
          SFButton(
            label: 'Score this look',
            icon: Icons.stars_rounded,
            variant: SFButtonVariant.secondary,
            onPressed: () => context.push(RoutePaths.lookScore, extra: LookScoreArgs(product: product, fit: job.fit)),
          ),
          const SizedBox(height: 10),
          // SRDS 2.3.6 / SFR-029: hairstyles that go with this outfit, straight from the try-on
          SFButton(
            label: 'Find a matching hairstyle',
            icon: Icons.face_retouching_natural,
            variant: SFButtonVariant.secondary,
            onPressed: () {
              ref.read(hairstyleOutfitProvider.notifier).state = product;
              context.go(RoutePaths.hairstyle);
            },
          ),
          const SizedBox(height: 10),
          SFButton(
            label: state.savedToWardrobe ? 'Saved to wardrobe' : 'Save to wardrobe',
            icon: state.savedToWardrobe ? Icons.check_rounded : Icons.checkroom_rounded,
            onPressed: state.savedToWardrobe
                ? null
                : () {
                    var item = product.withTryOn(job.storagePaths);
                    // SFR-035: with the hairstyle chosen for this outfit, if there is one
                    final hair = ref.read(chosenHairstyleProvider);
                    if (hair != null && ref.read(hairstyleOutfitProvider)?.key == product.key) {
                      item = item.withHairstyle(hair.toWardrobeJson());
                    }
                    ref.read(wardrobeNotifierProvider.notifier).saveProduct(item);
                    controller.markSaved();
                    _snack(context, item.hasHairstyle ? 'Saved with your try-on and hairstyle'
                        : 'Saved with your try-on');
                  },
          ),
          const SizedBox(height: 10),
          SFButton(
            label: 'View on store',
            variant: SFButtonVariant.outline,
            icon: Icons.open_in_new_rounded,
            onPressed: () => openStoreLink(context, product.productUrl),
          ),
          const SizedBox(height: 10),
        ],
        Row(
          children: [
            Expanded(
              child: _PillButton(
                icon: Icons.photo_camera_back_rounded,
                label: 'New photos',
                onTap: controller.backToSetup,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _PillButton(
                icon: Icons.swap_horiz_rounded,
                label: 'Other clothes',
                filled: product == null,
                onTap: controller.clearProduct,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Text(
          'AI-generated preview: colours, fit and the back of the garment are the AI\'s best guess from the photo.',
          textAlign: TextAlign.center,
          style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
        ),
      ],
    );
  }
}

/// Downloads the generated images (the real VTON output, full resolution) and
/// saves them for the user. Returns an error message, or null when all saved.
Future<String?> downloadTryOnImages(WidgetRef ref, Map<TryOnAngle, String> urls) async {
  final dio = ref.read(externalDioProvider); // signed URLs: no login token needed or sent
  final stamp = DateTime.now().toIso8601String().replaceAll(RegExp(r'[^0-9]'), '').substring(0, 14);
  try {
    for (final e in urls.entries) {
      final res = await dio.get<List<int>>(e.value, options: Options(responseType: ResponseType.bytes));
      final data = res.data;
      if (data == null || data.isEmpty) return "Couldn't download the image. Please try again.";
      await saveImageBytes(Uint8List.fromList(data), 'smartfit-tryon-${e.key.id}-$stamp');
    }
    return null;
  } on SaveImageException catch (e) {
    return e.message;
  } catch (_) {
    return "Couldn't download the image. Check your connection and try again.";
  }
}

class _DownloadButton extends ConsumerStatefulWidget {
  const _DownloadButton({required this.urls});

  final Map<TryOnAngle, String> urls;

  @override
  ConsumerState<_DownloadButton> createState() => _DownloadButtonState();
}

class _DownloadButtonState extends ConsumerState<_DownloadButton> {
  bool _busy = false;

  Future<void> _download() async {
    setState(() => _busy = true);
    final error = await downloadTryOnImages(ref, widget.urls);
    if (!mounted) return;
    setState(() => _busy = false);
    _snack(context, error ?? 'Saved to $savedImageLocation');
  }

  @override
  Widget build(BuildContext context) {
    final n = widget.urls.length;
    return SFButton(
      label: n > 1 ? 'Download all $n images' : 'Download image',
      icon: Icons.download_rounded,
      isLoading: _busy,
      onPressed: n == 0 ? null : _download,
    );
  }
}

/// "Your outfit is ready!" with "Complete your look – Try hairstyles" (24 Nov 2026).
class _CompleteLookCard extends StatelessWidget {
  const _CompleteLookCard({required this.loading, required this.onPressed});

  final bool loading;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final cs = context.cs;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.sf.highlight.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: context.sf.highlight.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Your outfit is ready!', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text(
            'See hairstyles that suit your face and this outfit, on this same picture. Your try-on stays as it is.',
            style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant, height: 1.35),
          ),
          const SizedBox(height: 10),
          SFButton(
            label: 'Complete your look – Try hairstyles',
            icon: Icons.face_retouching_natural,
            isLoading: loading,
            onPressed: loading ? null : onPressed,
          ),
        ],
      ),
    );
  }
}

/// "Try-on details": the garment, what it was recognised as, how it was tried on, and the size.
class TryOnDetailsCard extends StatelessWidget {
  const TryOnDetailsCard({super.key, required this.details});

  final TryOnDetails details;

  @override
  Widget build(BuildContext context) {
    final cs = context.cs;
    final d = details;
    final rows = <(IconData, String, String)>[
      (Icons.checkroom_rounded, 'Garment', d.garment),
      if (d.garmentType != null) (Icons.category_rounded, 'Recognised as', d.garmentType!),
      (Icons.accessibility_new_rounded, 'Tried on as', d.triedAs),
      if (d.yourSize != null)
        (
          Icons.straighten_rounded,
          'Your size',
          d.sizeInStock == true ? '${d.yourSize} · in stock' : d.yourSize!,
        ),
    ];
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: cs.surfaceContainerLow,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Try-on details', style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          for (final (icon, label, value) in rows)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 3),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(icon, size: 18, color: cs.onSurfaceVariant),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 104,
                    child: Text(label, style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant)),
                  ),
                  Expanded(child: Text(value, style: AppTextStyles.bodySm.copyWith(fontWeight: FontWeight.w600))),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _FitNote extends StatelessWidget {
  const _FitNote({required this.fit});

  final TryOnFit fit;

  @override
  Widget build(BuildContext context) {
    final (colour, icon, title) = switch (fit.status) {
      TryOnFitStatus.fits => (
          Colors.green.shade600,
          Icons.verified_rounded,
          fit.size != null ? 'Fits you · size ${fit.size}' : 'Fits you',
        ),
      TryOnFitStatus.small => (Colors.red.shade600, Icons.straighten_rounded, 'This size is small for you'),
      TryOnFitStatus.big => (Colors.orange.shade700, Icons.straighten_rounded, 'This size is big for you'),
      TryOnFitStatus.unknown => (context.cs.onSurfaceVariant, Icons.info_outline_rounded, 'Fit not checked'),
    };
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: colour.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: colour.withValues(alpha: 0.4)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: colour),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w700)),
                if (fit.note.isNotEmpty)
                  Text(
                    fit.note,
                    style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant, height: 1.35),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ── SFR-027: can't be tried on, and errors ───────────────────────────────────

class _UnavailableView extends ConsumerWidget {
  const _UnavailableView({required this.state});

  final TryOnState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final product = state.product;
    final controller = ref.read(tryOnControllerProvider.notifier);
    final f = state.failure;
    final reason = f is TryOnUnavailableFailure ? f.reason : null;
    final gone = reason == 'gone'; // the brand no longer sells it (or it's sold out)
    final title = switch (reason) {
      'garment_image' => "We couldn't load this item's photo",
      'gone' => 'No longer available',
      'gender' => 'Not for your profile',
      'size_sold_out' => 'Your size is sold out', // SFR-025
      'size_not_made' => 'Not available in your size', // SFR-025, report TC-17
      'size_too_small' => 'Not available in your size',
      _ => "This one can't be tried on",
    };
    return ListView(
      padding: EdgeInsets.fromLTRB(20, 8, 20, _navSpace(context) + 24),
      children: [
        Icon(
          switch (reason) {
            'garment_image' => Icons.image_not_supported_outlined,
            'gone' => Icons.remove_shopping_cart_outlined,
            'gender' => Icons.wc_rounded,
            'size_sold_out' || 'size_not_made' || 'size_too_small' => Icons.straighten_rounded,
            _ => Icons.do_not_disturb_on_outlined,
          },
          size: 56,
          color: context.cs.primary,
        ),
        const SizedBox(height: 12),
        Text(
          title,
          textAlign: TextAlign.center,
          style: AppTextStyles.headlineSm.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 8),
        Text(state.failure?.message ?? '', textAlign: TextAlign.center, style: AppTextStyles.bodyMd),
        const SizedBox(height: 20),
        if (product != null && !gone) ...[
          // Alternative viewing option (SFR-027): the store's own photo, zoomable, and the product page.
          TurntableViewer(
            frames: [TurntableFrame(image: _remote(product.imageUrl ?? ''), label: 'Store photo')],
            initialAutoSpin: false,
          ),
          const SizedBox(height: 16),
          SFButton(
            label: 'View on store',
            icon: Icons.open_in_new_rounded,
            onPressed: () => openStoreLink(context, product.productUrl),
          ),
          const SizedBox(height: 10),
        ],
        SFButton(
          label: product == null ? 'Change clothes or measurements' : 'Try something else',
          variant: product == null || gone ? SFButtonVariant.primary : SFButtonVariant.outline,
          onPressed: controller.clearProduct,
        ),
      ],
    );
  }
}

class _ErrorView extends ConsumerWidget {
  const _ErrorView({required this.state});

  final TryOnState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final controller = ref.read(tryOnControllerProvider.notifier);
    final failure = state.failure;
    final notConnected = failure?.code == 'TRYON_NOT_CONNECTED';
    return _CenteredMessage(
      icon: notConnected ? Icons.cloud_off_rounded : Icons.error_outline_rounded,
      title: notConnected ? 'The AI studio is offline' : "That didn't work",
      message: failure?.message ?? "We couldn't make your try-on this time.",
      actionLabel: 'Try again',
      onAction: controller.start,
      secondaryLabel: 'Change photos',
      onSecondary: controller.backToSetup,
    );
  }
}

// ── small pieces ─────────────────────────────────────────────────────────────

class _CenteredMessage extends StatelessWidget {
  const _CenteredMessage({
    required this.icon,
    required this.title,
    required this.message,
    this.actionLabel,
    this.onAction,
    this.secondaryLabel,
    this.onSecondary,
  });

  final IconData icon;
  final String title;
  final String message;
  final String? actionLabel;
  final VoidCallback? onAction;
  final String? secondaryLabel;
  final VoidCallback? onSecondary;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(32, 16, 32, _navSpace(context) + 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 64, color: context.cs.primary).animate().fadeIn().scale(begin: const Offset(0.8, 0.8)),
            const SizedBox(height: 16),
            Text(
              title,
              textAlign: TextAlign.center,
              style: AppTextStyles.headlineSm.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: AppTextStyles.bodyMd.copyWith(color: context.cs.onSurfaceVariant, height: 1.45),
            ),
            if (actionLabel != null) ...[
              const SizedBox(height: 24),
              SFButton(label: actionLabel!, onPressed: onAction),
            ],
            if (secondaryLabel != null) ...[
              const SizedBox(height: 8),
              TextButton(onPressed: onSecondary, child: Text(secondaryLabel!)),
            ],
          ],
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge({required this.text, this.icon});

  final String text;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.55), borderRadius: BorderRadius.circular(99)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[Icon(icon, size: 13, color: Colors.white), const SizedBox(width: 4)],
          Text(
            text,
            style: AppTextStyles.labelSm.copyWith(color: Colors.white, fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }
}

/// Screenshot tests: a clothes photo already picked (and its type), since a
/// test can't open the gallery.
@visibleForTesting
(Uint8List, GarmentType?)? debugPickedClothes;

/// Screenshot tests swap the viewer's network images for local ones.
@visibleForTesting
ImageProvider Function(String url)? debugTryOnImageOverride;

ImageProvider _remote(String url) => debugTryOnImageOverride?.call(url) ?? NetworkImage(url);

void _snack(BuildContext context, String message) {
  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(content: Text(message), behavior: SnackBarBehavior.floating, margin: const EdgeInsets.all(20)),
  );
}

/// "How did the try-on turn out?" (22 Nov 2026, learning from real users): stars, the problems the
/// shopper saw, and an opt-in to let SmartFit learn from this try-on. Only with that tick are the
/// photo, the garment and the result kept (in the shopper's own private folder, deleted with their
/// account) for retraining the try-on model; the stars and problems alone are always stored.
class _RateTryOn extends ConsumerStatefulWidget {
  const _RateTryOn({super.key, required this.job});

  final TryOnJob job;

  @override
  ConsumerState<_RateTryOn> createState() => _RateTryOnState();
}

class _RateTryOnState extends ConsumerState<_RateTryOn> {
  static const _problems = {
    'face': 'My face changed',
    'body': 'My body or pose changed',
    'garment': 'The garment looks wrong',
    'colour': 'Wrong colour',
    'background': 'The picture is broken',
    'blurry': 'Blurry',
  };

  final _comment = TextEditingController();
  final _picked = <String>{};
  int _stars = 0;
  bool _consent = false;
  bool _sending = false;
  bool _sent = false;
  bool _kept = false;

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    setState(() => _sending = true);
    try {
      final kept = await ref.read(tryOnApiServiceProvider).rate(
            widget.job.jobId,
            rating: _stars,
            problems: _picked.toList()..sort(),
            comment: _comment.text,
            consent: _consent,
            productId: widget.job.productId,
          );
      if (!mounted) return;
      setState(() {
        _sent = true;
        _kept = kept;
      });
    } on Failure catch (f) {
      if (mounted) _snack(context, f.message);
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    // its own group with separate children (as the look score's rating; screen readers and the E2E tests)
    return Semantics(
      container: true,
      explicitChildNodes: true,
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: context.cs.surfaceContainerLow,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: AppColors.ink, width: AppBorders.width),
        ),
        child: _sent
            ? Row(
                children: [
                  Icon(Icons.check_circle_rounded, color: context.cs.primary),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      _kept
                          ? 'Thanks! SmartFit will learn from this try-on.'
                          : 'Thanks for rating this try-on.',
                      style: AppTextStyles.bodyMd.copyWith(fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              )
            : Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('How did the try-on turn out?',
                      style: AppTextStyles.titleSm.copyWith(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 4),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      for (var star = 1; star <= 5; star++)
                        IconButton(
                          tooltip: '$star star${star == 1 ? '' : 's'}',
                          icon: Icon(
                            _stars >= star ? Icons.star_rounded : Icons.star_outline_rounded,
                            color: const Color(0xFFF5A524),
                            size: 32,
                          ),
                          onPressed: () => setState(() => _stars = star),
                        ),
                    ],
                  ),
                  if (_stars > 0) ...[
                    const SizedBox(height: 4),
                    Text(_stars >= 4 ? 'Anything off? (optional)' : 'What went wrong?',
                        style: AppTextStyles.labelLg.copyWith(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        for (final e in _problems.entries)
                          FilterChip(
                            label: Text(e.value),
                            selected: _picked.contains(e.key),
                            onSelected: (on) => setState(() => on ? _picked.add(e.key) : _picked.remove(e.key)),
                          ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Semantics(
                      container: true,
                      child: TextField(
                        controller: _comment,
                        maxLength: 500,
                        minLines: 1,
                        maxLines: 3,
                        decoration: const InputDecoration(labelText: 'Comment (optional)'),
                      ),
                    ),
                    CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      controlAffinity: ListTileControlAffinity.leading,
                      value: _consent,
                      onChanged: (v) => setState(() => _consent = v ?? false),
                      title: Text('Let SmartFit learn from this try-on',
                          style: AppTextStyles.bodyMd.copyWith(fontWeight: FontWeight.w600)),
                      subtitle: Text(
                        'Your photo, the garment and this result are kept privately to improve the try-on '
                        'model. Never shared; deleted with your account.',
                        style: AppTextStyles.bodySm.copyWith(color: context.cs.onSurfaceVariant),
                      ),
                    ),
                    Align(
                      alignment: Alignment.centerRight,
                      child: FilledButton.icon(
                        onPressed: _sending ? null : _send,
                        icon: const Icon(Icons.send_rounded, size: 18),
                        label: const Text('Send rating'),
                      ),
                    ),
                  ],
                ],
              ),
      ),
    );
  }
}

// ── saved try-ons (29 Nov 2026) ──────────────────────────────────────────────

/// "Your saved try-ons" on the try-on screen: the newest ones in a row, "See all" for the rest.
class _SavedTryOnsStrip extends ConsumerWidget {
  const _SavedTryOnsStrip();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final saved = ref.watch(savedTryOnsProvider);
    final items = saved.valueOrNull ?? const <SavedTryOn>[];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Icon(Icons.bookmarks_rounded, size: 20, color: context.sf.highlight),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                items.isEmpty ? 'Your saved try-ons' : 'Your saved try-ons (${items.length})',
                style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            if (items.length > 3) TextButton(onPressed: () => _showAllSaved(context), child: const Text('See all')),
          ],
        ),
        const SizedBox(height: 8),
        if (saved.isLoading && items.isEmpty)
          const SizedBox(height: 120, child: Center(child: SFLoader(size: 40)))
        else if (saved.hasError && items.isEmpty)
          _SavedNote(
            text: "Couldn't load your saved try-ons.",
            action: 'Try again',
            onAction: () => ref.read(savedTryOnsProvider.notifier).load(),
          )
        else if (items.isEmpty)
          const _SavedNote(text: 'Tap "Save to my try-ons" on a result to keep it here, on any phone you use.')
        else
          SizedBox(
            height: 176,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: items.length.clamp(0, 10),
              separatorBuilder: (_, _) => const SizedBox(width: 10),
              itemBuilder: (context, i) => SizedBox(width: 120, child: _SavedTryOnCard(saved: items[i])),
            ),
          ),
      ],
    );
  }
}

class _SavedNote extends StatelessWidget {
  const _SavedNote({required this.text, this.action, this.onAction});

  final String text;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(color: context.cs.surfaceContainerLow, borderRadius: BorderRadius.circular(16)),
      child: Row(
        children: [
          Expanded(child: Text(text, style: AppTextStyles.bodySm.copyWith(height: 1.4))),
          if (action != null) TextButton(onPressed: onAction, child: Text(action!)),
        ],
      ),
    );
  }
}

/// The signed link of one saved try-on's picture (links expire, so they are asked for when shown).
final _savedCoverUrlProvider = FutureProvider.autoDispose.family<String?, String>((ref, path) async {
  final urls = await ref.watch(tryOnApiServiceProvider).sign([path]);
  return urls[path];
});

class _SavedTryOnCard extends ConsumerWidget {
  const _SavedTryOnCard({required this.saved});

  final SavedTryOn saved;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cover = saved.coverPath;
    final url = cover == null ? null : ref.watch(_savedCoverUrlProvider(cover)).valueOrNull;
    final brand = saved.product?['brand'] as String?;
    return Semantics(
      button: true,
      label: 'Saved try-on: ${saved.title}',
      child: Material(
        color: context.sf.surfaceElevated,
        // neo-brutalism (30 Nov 2026): the saved try-on tile has the ink outline
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          side: const BorderSide(color: AppColors.ink, width: AppBorders.width),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => showSavedTryOnSheet(context, saved),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    if (url != null)
                      Image(image: _remote(url), fit: BoxFit.cover, errorBuilder: (_, _, _) => const SizedBox())
                    else
                      Center(child: Icon(Icons.checkroom_rounded, color: context.cs.primary)),
                    if (saved.paths.length > 1)
                      const Positioned(
                        top: 6,
                        left: 6,
                        child: Icon(Icons.threesixty_rounded, size: 18, color: Colors.white,
                            shadows: [Shadow(blurRadius: 6, color: Colors.black54)]),
                      ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(8, 6, 8, 8),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      saved.isOwnClothes ? 'My clothes' : (brand ?? 'Store'),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: AppTextStyles.labelSm.copyWith(color: context.cs.primary, fontWeight: FontWeight.w700),
                    ),
                    Text(saved.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: AppTextStyles.bodySm),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

Future<void> _showAllSaved(BuildContext context) {
  return showModalBottomSheet<void>(
    useRootNavigator: true,
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => FractionallySizedBox(
      heightFactor: 0.9,
      child: Consumer(
        builder: (context, ref, _) {
          final items = ref.watch(savedTryOnsProvider).valueOrNull ?? const <SavedTryOn>[];
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 12),
                child: Text('Your saved try-ons (${items.length})',
                    style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
              ),
              Expanded(
                child: GridView.builder(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 3,
                    mainAxisSpacing: 10,
                    crossAxisSpacing: 10,
                    childAspectRatio: 0.62,
                  ),
                  itemCount: items.length,
                  itemBuilder: (context, i) => _SavedTryOnCard(saved: items[i]),
                ),
              ),
            ],
          );
        },
      ),
    ),
  );
}

/// One saved try-on: its sides in the 360° viewer, download, and remove.
Future<void> showSavedTryOnSheet(BuildContext context, SavedTryOn saved) {
  final ordered = [for (final a in TryOnAngle.values) if (saved.paths[a.id] != null) a];
  return showModalBottomSheet<void>(
    useRootNavigator: true,
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (sheetContext) => FractionallySizedBox(
      heightFactor: 0.9,
      child: Consumer(
        builder: (context, ref, _) => FutureBuilder<Map<String, String>>(
          future: ref.read(tryOnApiServiceProvider).sign([for (final a in ordered) saved.paths[a.id]!]),
          builder: (context, snap) {
            if (snap.connectionState != ConnectionState.done) {
              return const Center(child: SFLoader(label: 'Opening your try-on…'));
            }
            final urls = snap.data ?? const <String, String>{};
            final frames = [
              for (final a in ordered)
                if (urls[saved.paths[a.id]] != null)
                  TurntableFrame(image: _remote(urls[saved.paths[a.id]]!), label: a.label),
            ];
            return ListView(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
              children: [
                Text(saved.title, style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
                const SizedBox(height: 12),
                if (frames.isEmpty)
                  const _CenteredMessage(
                    icon: Icons.image_not_supported_outlined,
                    title: "Couldn't open this try-on",
                    message: 'Check your connection and try again.',
                  )
                else ...[
                  TurntableViewer(frames: frames),
                  const SizedBox(height: 16),
                  _DownloadButton(urls: {
                    for (final a in ordered)
                      if (urls[saved.paths[a.id]] != null) a: urls[saved.paths[a.id]]!,
                  }),
                ],
                const SizedBox(height: 10),
                SFButton(
                  label: 'Remove from my try-ons',
                  icon: Icons.delete_outline_rounded,
                  variant: SFButtonVariant.outline,
                  onPressed: () async {
                    final ok = await showDialog<bool>(
                      context: context,
                      builder: (d) => AlertDialog(
                        title: const Text('Remove this try-on?'),
                        content: const Text('It will no longer show in your saved try-ons.'),
                        actions: [
                          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
                          TextButton(onPressed: () => Navigator.pop(d, true), child: const Text('Remove')),
                        ],
                      ),
                    );
                    if (ok != true || !context.mounted) return;
                    try {
                      await ref.read(savedTryOnsProvider.notifier).remove(saved.id);
                      if (sheetContext.mounted) Navigator.pop(sheetContext);
                    } catch (_) {
                      if (context.mounted) _snack(context, "Couldn't remove it. Please try again.");
                    }
                  },
                ),
              ],
            );
          },
        ),
      ),
    ),
  );
}

class _SaveTryOnButton extends ConsumerStatefulWidget {
  const _SaveTryOnButton({required this.job, required this.product, required this.title});

  final TryOnJob job;
  final ProductRecommendation? product;
  final String title;

  @override
  ConsumerState<_SaveTryOnButton> createState() => _SaveTryOnButtonState();
}

class _SaveTryOnButtonState extends ConsumerState<_SaveTryOnButton> {
  bool _busy = false;

  Future<void> _save() async {
    setState(() => _busy = true);
    try {
      await ref.read(savedTryOnsProvider.notifier).save(
            title: widget.title,
            paths: widget.job.storagePaths,
            jobId: widget.job.jobId,
            product: widget.product?.toJson(),
          );
      if (mounted) _snack(context, 'Saved to your try-ons. Find it at the top of the Try-On screen.');
    } catch (_) {
      if (mounted) _snack(context, "Couldn't save this try-on. Please try again.");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.watch(savedTryOnsProvider); // rebuilt when the list changes
    final saved = ref.read(savedTryOnsProvider.notifier).isSaved(widget.job.storagePaths);
    return SFButton(
      label: saved ? 'Saved to my try-ons' : 'Save to my try-ons',
      icon: saved ? Icons.bookmark_added_rounded : Icons.bookmark_add_outlined,
      isLoading: _busy,
      onPressed: saved || _busy ? null : _save,
    );
  }
}


/// "See it in 3D" under a finished try-on (2 Dec 2026): a 3D model of the user in the outfit, made on
/// the GPU from the try-on picture, shown as 36 views to drag round (it also turns by itself).
class Spin3DSection extends ConsumerStatefulWidget {
  const Spin3DSection({super.key, required this.jobId});

  final String jobId;

  @override
  ConsumerState<Spin3DSection> createState() => _Spin3DSectionState();
}

class _Spin3DSectionState extends ConsumerState<Spin3DSection> {
  @override
  void initState() {
    super.initState();
    // what is shown belongs to this try-on (another try-on starts from nothing)
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ref.read(spin3dControllerProvider.notifier).follow(widget.jobId);
    });
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(spin3dControllerProvider);
    final mine = s.jobId == widget.jobId;
    final job = mine ? s.job : null;
    final controller = ref.read(spin3dControllerProvider.notifier);

    if (job != null && job.isDone) {
      final frames = [
        for (var i = 0; i < job.frameUrls.length; i++)
          TurntableFrame(image: NetworkImage(job.frameUrls[i]), label: '${i * 360 ~/ job.frameUrls.length}°'),
      ];
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('In 3D', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text('Drag to turn. The back and sides are drawn by the AI from your try-on, so they are a close '
              'guess, not a photo.', style: AppTextStyles.bodySm.copyWith(color: context.sf.textMuted)),
          if (job.isTestMode) ...[
            const SizedBox(height: 8),
            const NoticeBanner(tone: NoticeTone.warning, title: 'Test mode',
                message: 'The AI studio is not connected, so this is a placeholder turn, not a real 3D model.'),
          ],
          const SizedBox(height: 10),
          TurntableViewer(frames: frames, aspectRatio: 3 / 5),
        ],
      );
    }
    if (mine && s.running) {
      final est = job?.estimatedSeconds ?? 180;
      final elapsed = job?.elapsedSeconds ?? 0;
      return SFGlassCard(
        padding: const EdgeInsets.all(AppSpace.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Building your 3D model', style: AppTextStyles.titleMd.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text('About ${(est / 60).ceil()} minutes. You can look around the app meanwhile.',
                style: AppTextStyles.bodySm.copyWith(color: context.sf.textMuted)),
            const SizedBox(height: 10),
            LinearProgressIndicator(value: (elapsed / est).clamp(0.03, 0.95).toDouble()),
          ],
        ),
      );
    }
    final failure = mine ? (s.failure?.message ?? (job?.status == 'failed' ? job?.message : null)) : null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (failure != null) ...[
          NoticeBanner(tone: NoticeTone.error, title: "The 3D view couldn't be made", message: failure),
          const SizedBox(height: 8),
        ],
        SFButton(
          label: failure != null ? 'Try the 3D view again' : 'See it in 3D',
          icon: Icons.threesixty_rounded,
          variant: SFButtonVariant.outline,
          onPressed: () => controller.start(widget.jobId),
        ),
      ],
    );
  }
}
