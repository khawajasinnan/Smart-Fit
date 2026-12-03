import 'package:flutter/material.dart';
import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';

/// The AI stylist's face, the stylist's icon everywhere in the app: Zeno (the genie boy) or Aiza (the
/// girl), whichever the user sees (StylistChoice; 25 Nov 2026, from the user's UI images).
class ZaynAvatar extends StatelessWidget {
  const ZaynAvatar({super.key, this.size = 36, this.ring = false});

  static const assets = {
    Stylist.zayn: 'assets/mascot/v3/avatar_zeno.webp',
    Stylist.aiza: 'assets/mascot/v3/avatar_aiza.webp',
  };

  final double size;

  /// A thin white ring (on gradient buttons).
  final bool ring;

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<Stylist>(
      valueListenable: StylistChoice.current,
      builder: (context, stylist, _) {
        final image = ClipOval(
          child: Image.asset(
            assets[stylist]!,
            width: size,
            height: size,
            fit: BoxFit.cover,
            filterQuality: FilterQuality.medium,
            semanticLabel: '${stylist.displayName}, your AI stylist',
            errorBuilder: (_, _, _) => Icon(Icons.person_rounded, size: size * 0.6, color: Colors.white),
          ),
        );
        if (!ring) return SizedBox(width: size, height: size, child: image);
        return Container(
          width: size,
          height: size,
          padding: const EdgeInsets.all(1.5),
          decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.white.withValues(alpha: 0.9)),
          child: image,
        );
      },
    );
  }
}
