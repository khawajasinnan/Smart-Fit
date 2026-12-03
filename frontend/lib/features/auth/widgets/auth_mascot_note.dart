import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// The two stylists, Zeno and Aiza, greeting the user on the login and sign-up forms (29 Nov 2026).
/// Before login the app doesn't know who is using it, so both are shown. Purely decorative.
class AuthMascotNote extends StatelessWidget {
  const AuthMascotNote({
    super.key,
    this.title = 'Your style, your way.',
    this.subtitle = 'A few details help make it feel like yours.',
  });

  /// Login: "Welcome back" words; sign-up: an introduction.
  const AuthMascotNote.login({super.key})
      : title = 'Your stylists missed you',
        subtitle = 'Zeno and Aiza remember your size and taste.';

  const AuthMascotNote.register({super.key})
      : title = 'Meet Zeno and Aiza',
        subtitle = 'Your two AI stylists. A few details and they know your style.';

  final String title;
  final String subtitle;

  static const boyAsset = 'assets/mascot/v3/zeno_present.webp';
  static const girlAsset = 'assets/mascot/v3/aiza_present.webp';

  @override
  Widget build(BuildContext context) {
    Widget character(String asset) => Image.asset(
          asset,
          width: 44,
          height: 58,
          cacheWidth: 180,
          fit: BoxFit.contain,
          alignment: Alignment.bottomCenter,
          // no grey box while the picture loads
          frameBuilder: (_, child, frame, sync) => AnimatedOpacity(
            opacity: sync || frame != null ? 1 : 0,
            duration: const Duration(milliseconds: 250),
            child: child,
          ),
        );

    return Row(
      children: [
        Container(
          width: 80,
          height: 60,
          decoration: BoxDecoration(
            color: context.sf.surfaceSunken,
            borderRadius: BorderRadius.circular(18),
          ),
          clipBehavior: Clip.antiAlias,
          child: ExcludeSemantics(
            child: Stack(
              key: const ValueKey('auth-form-mascot'),
              children: [
                Positioned(left: 0, bottom: 0, child: character(boyAsset)),
                Positioned(right: 0, bottom: 0, child: character(girlAsset)),
              ],
            ),
          ),
        ),
        const SizedBox(width: AppSpace.md),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: AppTextStyles.titleMd.copyWith(color: context.sf.ink)),
              const SizedBox(height: AppSpace.xxs),
              Text(subtitle, style: AppTextStyles.bodySm.copyWith(color: context.sf.textMuted)),
            ],
          ),
        ),
      ],
    );
  }
}
