import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/providers/supabase_provider.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/features/hairstyle/data/hairstyle_api_service.dart';
import 'package:smartfit/features/hairstyle/data/hairstyle_models.dart';
import 'package:smartfit/features/hairstyle/providers/hairstyle_provider.dart';
import 'package:smartfit/features/profile/providers/profile_provider.dart';
import 'package:smartfit/shared_widgets/sf_button.dart';
import 'package:smartfit/shared_widgets/sf_loader.dart';

/// How many gallery styles can be drawn at once (one GPU each).
const kMaxPicks = 4;

/// The preset hairstyle gallery (2 Dec 2026, the user: "predefined hairstyles that the user can check and
/// generate on their face", like HairAide's style picker): every style in the catalog for the profile's
/// gender, filtered by length; pick up to [kMaxPicks] and they are drawn on the user's photo. Returns the
/// picked style ids (null: closed without picking).
Future<List<String>?> showStyleGallery(BuildContext context, WidgetRef ref) {
  final uid = ref.read(currentUserProvider)?.id;
  final gender = catalogGender(uid == null ? null : ref.read(profileNotifierProvider(uid)).valueOrNull?.gender);
  return showModalBottomSheet<List<String>>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    // 3 Dec 2026: at 0.9 of the screen plus the drag handle the sheet ran past the bottom and its "Try"
    // button was cut off (the user picked 4 styles and found no way on); now it fits, inside the safe area
    builder: (_) => FractionallySizedBox(heightFactor: 0.86, child: SafeArea(top: false, child: StyleGallery(gender: gender))),
  );
}

class StyleGallery extends ConsumerStatefulWidget {
  const StyleGallery({super.key, this.gender});

  final String? gender;

  @override
  ConsumerState<StyleGallery> createState() => _StyleGalleryState();
}

class _StyleGalleryState extends ConsumerState<StyleGallery> {
  String _length = 'all';
  final List<String> _picked = [];

  void _done() => Navigator.of(context).pop(List<String>.of(_picked));

  void _toggle(String id) {
    setState(() {
      if (_picked.contains(id)) {
        _picked.remove(id);
      } else if (_picked.length < kMaxPicks) {
        _picked.add(id);
      } else {
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          const SnackBar(content: Text('You can try up to $kMaxPicks styles at once.')),
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final styles = ref.watch(hairstyleCatalogProvider(widget.gender));
    final cs = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(AppSpace.md, 0, AppSpace.md, AppSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(child: Text('Hairstyle gallery', style: AppTextStyles.titleLg)),
              // the way on is always in sight, also at the top (3 Dec 2026)
              FilledButton.icon(
                onPressed: _picked.isEmpty ? null : _done,
                icon: const Icon(Icons.arrow_forward_rounded, size: 18),
                label: Text(_picked.isEmpty ? 'Next' : 'Next (${_picked.length})'),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text('Pick up to $kMaxPicks styles and see them on your own photo.',
              style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant)),
          const SizedBox(height: 12),
          // the lengths, then updos and braids (2 Dec 2026); one scrolling row on a narrow phone
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final (key, label) in const [
                  ('all', 'All'),
                  ('short', 'Short'),
                  ('medium', 'Medium'),
                  ('long', 'Long'),
                  ('updo', 'Updos & braids'),
                ]) ...[
                  ChoiceChip(
                    label: Text(label),
                    selected: _length == key,
                    onSelected: (_) => setState(() => _length = key),
                  ),
                  const SizedBox(width: 8),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),
          Expanded(
            child: styles.when(
              loading: () => const Center(child: SFLoader()),
              error: (_, _) => Center(
                child: TextButton.icon(
                  onPressed: () => ref.invalidate(hairstyleCatalogProvider(widget.gender)),
                  icon: const Icon(Icons.refresh_rounded),
                  label: const Text("The gallery couldn't load. Try again"),
                ),
              ),
              data: (all) {
                final shown = [for (final s in all) if (_length == 'all' || s.length == _length) s];
                if (shown.isEmpty) return const Center(child: Text('No styles of this kind yet.'));
                return GridView.builder(
                  gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                    maxCrossAxisExtent: 170,
                    mainAxisSpacing: 10,
                    crossAxisSpacing: 10,
                    childAspectRatio: 0.72,
                  ),
                  itemCount: shown.length,
                  itemBuilder: (_, i) => _StyleTile(
                    style: shown[i],
                    picked: _picked.indexOf(shown[i].id),
                    onTap: () => _toggle(shown[i].id),
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: 12),
          SFButton(
            label: _picked.isEmpty
                ? 'Pick a style'
                : 'Try ${_picked.length} style${_picked.length == 1 ? '' : 's'} on my photo',
            icon: Icons.auto_awesome_rounded,
            onPressed: _picked.isEmpty ? null : _done,
          ),
        ],
      ),
    );
  }
}

class _StyleTile extends StatelessWidget {
  const _StyleTile({required this.style, required this.picked, required this.onTap});

  final CatalogStyle style;
  final int picked; // -1: not picked; else its place in the order
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final on = picked >= 0;
    return Semantics(
      button: true,
      selected: on,
      label: '${style.name}, ${style.length}${on ? ', picked' : ''}',
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Container(
          decoration: BoxDecoration(
            color: cs.surfaceContainerLow,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: on ? cs.primary : cs.outline, width: on ? 3 : 1.5),
          ),
          padding: const EdgeInsets.all(6),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(10),
                      child: style.thumbBase64.isEmpty
                          ? Icon(Icons.content_cut_rounded, color: cs.onSurfaceVariant)
                          : Image.memory(base64Decode(style.thumbBase64), fit: BoxFit.contain, gaplessPlayback: true),
                    ),
                    if (on)
                      Positioned(
                        right: 4,
                        top: 4,
                        child: CircleAvatar(
                          radius: 12,
                          backgroundColor: cs.primary,
                          child: Text('${picked + 1}', style: AppTextStyles.labelSm.copyWith(color: cs.onPrimary)),
                        ),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 6),
              Text(style.name, maxLines: 2, overflow: TextOverflow.ellipsis, style: AppTextStyles.labelMd),
              Text(style.length == 'updo' ? 'updo / braid' : style.length,
                  style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant)),
            ],
          ),
        ),
      ),
    );
  }
}
