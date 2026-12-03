import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:go_router/go_router.dart';
import 'package:smartfit/core/router/route_paths.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/shared_widgets/garment_looks.dart';
import 'package:smartfit/shared_widgets/pressable.dart';
import 'package:smartfit/shared_widgets/sf_flat_art.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

/// Home's three studio cards: Body Scan, Virtual Try-On and AI Hairstyle, each with a simple flat
/// drawing (25 Nov 2026, the user's choice: no 3D pieces) of a dress form with a tape measure, a
/// kameez on a hanger in this launch's colour, and a face with a bob haircut.
class StudioSection extends StatelessWidget {
  const StudioSection({super.key, required this.onBodyScan});

  final VoidCallback onBodyScan;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _BodyScanCard(onTap: onBodyScan),
        const SizedBox(height: AppSpace.sm),
        SizedBox(
          height: 236,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: _StageCard(
                  art: FlatArt.tryOn,
                  colour: flatColourOf(GarmentLooks.current.look(Garment3D.kameez)),
                  title: 'Virtual\nTry-On',
                  subtitle: 'See it on you',
                  icon: Icons.checkroom_rounded,
                  onTap: () => context.go(RoutePaths.tryOn),
                ),
              ),
              const SizedBox(width: AppSpace.sm),
              Expanded(
                child: _StageCard(
                  art: FlatArt.hairstyle,
                  title: 'AI\nHairstyle',
                  subtitle: 'Complete your look',
                  icon: Icons.face_retouching_natural_rounded,
                  onTap: () => context.go(RoutePaths.hairstyle),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _BodyScanCard extends StatelessWidget {
  const _BodyScanCard({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final tt = context.tt;
    return Pressable(
      onTap: onTap,
      pressedScale: 0.98,
      semanticLabel: 'Body Scan: body type, size and skin tone in seconds',
      child: Container(
        height: 216,
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(AppRadius.xl - 4),
          border: Border.all(color: AppColors.ink, width: AppBorders.width),
          boxShadow: _stageShadow,
        ),
        child: Stack(
          fit: StackFit.expand,
          children: [
            const SFFlatStage(
              art: FlatArt.bodyScan,
              alignment: Alignment(0.9, 0),
              widthFactor: 0.42,
              padding: EdgeInsets.fromLTRB(0, 18, 8, 14),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 20, 0, 20),
              child: FractionallySizedBox(
                widthFactor: 0.58,
                alignment: Alignment.centerLeft,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Body scan', style: tt.labelMedium?.copyWith(color: AppColors.ink400)),
                    const SizedBox(height: 6),
                    // "in seconds" in purple (3 Dec 2026, the user: highlight specific words on Home)
                    Text.rich(
                      const TextSpan(children: [
                        TextSpan(text: 'Find your size\n'),
                        TextSpan(text: 'in seconds', style: TextStyle(color: AppColors.purpleLight)),
                      ]),
                      style: tt.headlineSmall?.copyWith(color: AppColors.ink, fontWeight: FontWeight.w700, height: 1.12),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Body type, size and skin tone from one photo',
                      maxLines: 2,
                      style: tt.bodySmall?.copyWith(color: AppColors.ink.withValues(alpha: 0.8)),
                    ),
                    const Spacer(),
                    const _StagePill(label: 'Start a scan', icon: Icons.arrow_forward_rounded),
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

class _StageCard extends StatelessWidget {
  const _StageCard({
    required this.art,
    this.colour,
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.onTap,
  });

  /// The drawing, and its garment's colour (the try-on card's changes every launch).
  final FlatArt art;
  final Color? colour;
  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final tt = context.tt;
    return Pressable(
      onTap: onTap,
      pressedScale: 0.97,
      semanticLabel: '${title.replaceAll('\n', ' ')}: $subtitle',
      child: Container(
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(AppRadius.lg),
          border: Border.all(color: AppColors.ink, width: AppBorders.width),
          boxShadow: _stageShadow,
        ),
        child: Stack(
          fit: StackFit.expand,
          children: [
            SFFlatStage(
              art: art,
              colour: colour,
              alignment: const Alignment(0, -1),
              padding: const EdgeInsets.fromLTRB(14, 14, 14, 78),
            ),
            // a scrim under the text
            const Positioned(
              left: 0,
              right: 0,
              bottom: 0,
              height: 110,
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [Color(0x00FFFFFF), Color(0xF2FFFFFF)],  // the white stage under the text
                  ),
                ),
              ),
            ),
            Positioned(
              left: 14,
              right: 12,
              bottom: 14,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(title, style: tt.titleLarge?.copyWith(color: AppColors.ink, fontWeight: FontWeight.w700, height: 1.1)),
                        const SizedBox(height: 3),
                        Text(subtitle, style: tt.bodySmall?.copyWith(color: AppColors.ink.withValues(alpha: 0.8))),
                      ],
                    ),
                  ),
                  Container(
                    width: 36,
                    height: 36,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: AppColors.neonGreen, // the neon accent (2 Dec 2026, the user)
                      border: Border.all(color: AppColors.ink, width: AppBorders.thin),
                    ),
                    child: Icon(icon, color: AppColors.ink, size: 18),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A small light pill on a dark stage ("Start a scan").
class _StagePill extends StatelessWidget {
  const _StagePill({required this.label, required this.icon});

  final String label;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
      decoration: BoxDecoration(
        color: AppColors.neonGreen, // the neon accent (2 Dec 2026, the user)
        borderRadius: AppRadius.mdAll,
        border: Border.all(color: AppColors.ink, width: 2),
        boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(2, 2))],
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Flexible(
            child: Text(label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: context.tt.labelLarge?.copyWith(color: AppColors.ink, fontWeight: FontWeight.w700)),
          ),
          const SizedBox(width: 6),
          const Icon(Icons.arrow_forward_rounded, size: 16, color: AppColors.ink),
        ],
      ),
    );
  }
}

const List<BoxShadow> _stageShadow = [
  BoxShadow(color: AppColors.ink, offset: Offset(4, 4)), // neo-brutalist hard shadow
];
