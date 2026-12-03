import 'package:flutter/material.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// Which photo the notice is about: a full-body photo for clothes, or a face photo for hairstyles.
enum PhotoNoticeKind {
  tryOn('photo_notice_hidden_tryon'),
  hairstyle('photo_notice_hidden_hairstyle');

  const PhotoNoticeKind(this.prefsKey);
  final String prefsKey;
}

class _Tip {
  const _Tip(this.icon, this.label);
  final IconData icon;
  final String label;
}

const _good = {
  PhotoNoticeKind.tryOn: [
    _Tip(Icons.person_rounded, 'Only you in the photo'),
    _Tip(Icons.accessibility_new_rounded, 'Head to toe, standing straight'),
    _Tip(Icons.wb_sunny_rounded, 'Good, even light'),
  ],
  PhotoNoticeKind.hairstyle: [
    _Tip(Icons.face_rounded, 'Face straight to the camera'),
    _Tip(Icons.vertical_align_top_rounded, 'Forehead and hairline visible'),
    _Tip(Icons.wb_sunny_rounded, 'Good, even light'),
  ],
};

const _avoid = [
  _Tip(Icons.masks_rounded, 'Face covered (mask, sunglasses)'),
  _Tip(Icons.zoom_out_map_rounded, 'Too far away'),
  _Tip(Icons.groups_rounded, 'Several people'),
  _Tip(Icons.blur_on_rounded, 'Blurry or dark'),
];

/// "Before you upload" (24 Nov 2026): what makes a good photo, shown before the camera or gallery opens,
/// until the user ticks "Don't show again". true = go on, false = the user closed it.
/// The server checks every photo anyway (blur, light, people, body visible) and says what's wrong.
Future<bool> showPhotoNotice(BuildContext context, {required PhotoNoticeKind kind}) async {
  final prefs = await SharedPreferences.getInstance();
  if (prefs.getBool(kind.prefsKey) ?? false) return true;
  if (!context.mounted) return false;
  final ok = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => PhotoNoticeSheet(kind: kind, onDone: (hide) async {
      if (hide) await prefs.setBool(kind.prefsKey, true);
    }),
  );
  return ok ?? false;
}

class PhotoNoticeSheet extends StatefulWidget {
  const PhotoNoticeSheet({super.key, required this.kind, required this.onDone});

  final PhotoNoticeKind kind;
  final Future<void> Function(bool hide) onDone;

  @override
  State<PhotoNoticeSheet> createState() => _PhotoNoticeSheetState();
}

class _PhotoNoticeSheetState extends State<PhotoNoticeSheet> {
  bool _hide = false;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final hair = widget.kind == PhotoNoticeKind.hairstyle;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Before you take your photo', style: AppTextStyles.headlineSm.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(
              hair
                  ? 'For hairstyles that suit you, we measure your face shape and hairline from the photo.'
                  : 'The try-on keeps you as you are and changes only the clothes, so a clear photo matters.',
              style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant, height: 1.4),
            ),
            const SizedBox(height: 16),
            _Group(title: 'Recommended', colour: Colors.green.shade600, good: true, tips: _good[widget.kind]!),
            const SizedBox(height: 14),
            _Group(title: 'Avoid', colour: Colors.red.shade600, good: false, tips: _avoid),
            const SizedBox(height: 12),
            Text(
              'Your result depends on the photo: light, angle and how much of you is visible.',
              style: AppTextStyles.bodySm.copyWith(color: cs.onSurfaceVariant),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              value: _hide,
              onChanged: (v) => setState(() => _hide = v ?? false),
              title: const Text("Don't show again"),
            ),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                style: FilledButton.styleFrom(backgroundColor: AppColors.pink, minimumSize: const Size.fromHeight(50)),
                onPressed: () async {
                  await widget.onDone(_hide);
                  if (context.mounted) Navigator.of(context).pop(true);
                },
                child: const Text('Got it'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Group extends StatelessWidget {
  const _Group({required this.title, required this.colour, required this.good, required this.tips});

  final String title;
  final Color colour;
  final bool good;
  final List<_Tip> tips;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: AppTextStyles.titleSm.copyWith(color: colour, fontWeight: FontWeight.w700)),
        const SizedBox(height: 8),
        Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [for (final t in tips) _TipTile(tip: t, colour: colour, good: good)],
        ),
      ],
    );
  }
}

class _TipTile extends StatelessWidget {
  const _TipTile({required this.tip, required this.colour, required this.good});

  final _Tip tip;
  final Color colour;
  final bool good;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return SizedBox(
      width: 98,
      child: Column(
        children: [
          Stack(
            clipBehavior: Clip.none,
            children: [
              Container(
                width: 86,
                height: 86,
                decoration: BoxDecoration(
                  color: context.sf.highlight.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: AppColors.ink, width: AppBorders.width),
                ),
                child: Icon(tip.icon, size: 40, color: good ? context.sf.highlight : cs.onSurfaceVariant),
              ),
              Positioned(
                right: -4,
                bottom: -4,
                child: CircleAvatar(
                  radius: 12,
                  backgroundColor: cs.surface,
                  child: Icon(good ? Icons.check_circle_rounded : Icons.cancel_rounded, size: 22, color: colour),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(tip.label, textAlign: TextAlign.center, style: AppTextStyles.labelSm, maxLines: 2),
        ],
      ),
    );
  }
}
