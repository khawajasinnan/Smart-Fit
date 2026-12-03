import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/shared_widgets/sf_garment_spin.dart';

import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';

import 'stylist_character.dart';
import 'zayn_mood.dart';
import 'zayn_voice.dart';

/// The stylist (Zeno or Aiza, StylistChoice) at the top of the AI stylist chat: large on a new chat,
/// compact once the conversation is going, always reacting. Tap to poke.
class ZaynHero extends ConsumerStatefulWidget {
  const ZaynHero({super.key, required this.compact});

  final bool compact;

  static const double expandedHeight = 300;
  static const double compactHeight = 108;

  @override
  ConsumerState<ZaynHero> createState() => _ZaynHeroState();
}

class _ZaynHeroState extends ConsumerState<ZaynHero>
    with WidgetsBindingObserver {
  bool _appVisible = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final visible = state == AppLifecycleState.resumed;
    if (!visible) {
      ref.read(zaynVoiceProvider.notifier).stop(); // never talk from the background
    }
    if (visible != _appVisible) setState(() => _appVisible = visible);
  }

  @override
  Widget build(BuildContext context) {
    final zayn = ref.watch(zaynProvider);
    final speaking = ref.watch(zaynVoiceProvider.select((v) => v.speaking));
    final reduced = MediaQuery.of(context).disableAnimations;
    // TickerMode is off while the chat tab is in the background (StatefulShellRoute).
    final active = _appVisible && TickerMode.valuesOf(context).enabled;
    final duration = reduced
        ? Duration.zero
        : const Duration(milliseconds: 420);
    const curve = Curves.easeOutCubic;
    final compact = widget.compact;
    final width = MediaQuery.sizeOf(context).width;
    final mascot = compact ? 104.0 : 250.0;

    return ValueListenableBuilder<Stylist>(
      valueListenable: StylistChoice.current,
      builder: (context, stylist, _) => Semantics(
        label:
            '${stylist.displayName}, your AI stylist, is ${zayn.mood.description}${speaking ? ' and talking' : ''}',
        button: true,
        onTapHint: 'poke ${stylist.displayName}',
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: () {
            HapticFeedback.selectionClick();
            ref.read(zaynProvider.notifier).poke();
          },
          child: AnimatedContainer(
            duration: duration,
            curve: curve,
            height: compact ? ZaynHero.compactHeight : ZaynHero.expandedHeight,
            child: Stack(
              clipBehavior: Clip.none,
              children: [
                // neo-brutalism (30 Nov 2026, the user's reference): the stylist on a hot-pink panel
                // with an ink outline and hard shadow, a lime starburst and a tilted lime name tag
                AnimatedPositioned(
                  duration: duration,
                  curve: curve,
                  left: compact ? 14 : 18,
                  top: compact ? 6 : 6,
                  width: compact ? 96 : width - 36,
                  height: compact ? 96 : ZaynHero.expandedHeight - 58,
                  child: const _PinkPanel(),
                ),
                if (!compact)
                  const Positioned(right: 10, top: -6, width: 70, height: 70, child: _Starburst()),
                AnimatedPositioned(
                  duration: duration,
                  curve: curve,
                  left: compact ? 14 : 24,
                  top: compact ? 6 : 0,
                  width: compact ? 96 : mascot,
                  height: compact ? 96 : ZaynHero.expandedHeight - 52,
                  child: ClipRect(
                    clipper: compact ? null : const _ClipBottom(),
                    child: StylistCharacter(
                      stylist: stylist,
                      mood: zayn.mood,
                      seq: zayn.seq,
                      speaking: speaking,
                      active: active,
                      glow: false,
                    ),
                  ),
                ),
                if (!compact)
                  Positioned(
                    right: 30,
                    top: 34,
                    child: _NameTag(name: stylist.displayName),
                  ),
                // Sound animation: a little equalizer badge while the stylist talks.
                AnimatedPositioned(
                  duration: duration,
                  curve: curve,
                  left: compact ? 14 + 96 - 26 : 24 + mascot - 40,
                  top: compact ? 96 - 22 : ZaynHero.expandedHeight - 104,
                  child: IgnorePointer(
                    child: AnimatedScale(
                      scale: speaking ? 1 : 0,
                      duration: reduced
                          ? Duration.zero
                          : const Duration(milliseconds: 220),
                      curve: Curves.easeOutBack,
                      child: ZaynSoundBars(
                        active: speaking && active,
                        animate: !reduced,
                      ),
                    ),
                  ),
                ),
                AnimatedPositioned(
                  duration: duration,
                  curve: curve,
                  left: compact ? 124 : 24,
                  right: compact ? 16 : 24,
                  top: compact ? 20 : null,
                  bottom: compact ? null : 0,
                  child: _QuipBubble(
                    text: zayn.quip,
                    seq: zayn.seq,
                    pointsLeft: compact,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The hot-pink block behind the stylist.
class _PinkPanel extends StatelessWidget {
  const _PinkPanel();

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        // cream green panel; muted sage in the dark theme (2 Dec 2026: the light panel glared there)
        color: Theme.of(context).brightness == Brightness.dark ? SFGarmentStage.plumDark : AppColors.surface1,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.ink, width: 2.5),
        boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(5, 5))],
      ),
    );
  }
}

/// Keeps the figure inside the pink panel at the bottom (the panel ends above the quip bubble).
class _ClipBottom extends CustomClipper<Rect> {
  const _ClipBottom();

  @override
  Rect getClip(Size size) => Rect.fromLTRB(-200, -200, size.width + 200, size.height - 4);

  @override
  bool shouldReclip(_ClipBottom oldClipper) => false;
}

/// The pink starburst in the chat header's corner.
class _Starburst extends StatelessWidget {
  const _Starburst();

  @override
  Widget build(BuildContext context) => const IgnorePointer(child: CustomPaint(painter: _BurstPainter()));
}

class _BurstPainter extends CustomPainter {
  const _BurstPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final c = size.center(Offset.zero);
    final outer = size.shortestSide / 2;
    final path = Path();
    const points = 12;
    for (var i = 0; i < points * 2; i++) {
      final r = i.isEven ? outer : outer * 0.62;
      final a = math.pi * i / points - math.pi / 2;
      final o = c + Offset(math.cos(a) * r, math.sin(a) * r);
      i == 0 ? path.moveTo(o.dx, o.dy) : path.lineTo(o.dx, o.dy);
    }
    path.close();
    canvas.drawPath(path.shift(const Offset(3, 3)), Paint()..color = AppColors.ink);
    canvas.drawPath(path, Paint()..color = AppColors.logoPink); // the user's choice (2 Dec 2026): a pink star
    canvas.drawPath(
      path,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.2
        ..color = AppColors.ink,
    );
  }

  @override
  bool shouldRepaint(_BurstPainter oldDelegate) => false;
}

/// "Zeno / Your AI Stylist": the tilted neon green tag.
class _NameTag extends StatelessWidget {
  const _NameTag({required this.name});

  final String name;

  @override
  Widget build(BuildContext context) {
    return Transform.rotate(
      angle: -0.08,
      child: Container(
        padding: const EdgeInsets.fromLTRB(12, 8, 14, 9),
        decoration: BoxDecoration(
          color: AppColors.neonGreen, // the user's choice (2 Dec 2026): a neon green name tag
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: AppColors.ink, width: 2.5),
          boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(3, 3))],
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(name,
                style: const TextStyle(
                    fontFamily: 'SpaceGrotesk',
                    fontSize: 22,
                    height: 1,
                    fontWeight: FontWeight.w700,
                    color: AppColors.ink)),
            const SizedBox(height: 3),
            const Text('Your AI Stylist',
                style: TextStyle(
                    fontFamily: 'SpaceGrotesk',
                    fontSize: 13,
                    height: 1,
                    fontWeight: FontWeight.w600,
                    color: AppColors.ink)),
          ],
        ),
      ),
    );
  }
}

class _QuipBubble extends StatelessWidget {
  const _QuipBubble({
    required this.text,
    required this.seq,
    required this.pointsLeft,
  });

  final String? text;
  final int seq;
  final bool pointsLeft;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final line = text;
    return AnimatedSwitcher(
      duration: MediaQuery.of(context).disableAnimations
          ? Duration.zero
          : const Duration(milliseconds: 260),
      transitionBuilder: (child, animation) => FadeTransition(
        opacity: animation,
        child: ScaleTransition(
          scale: Tween(begin: 0.92, end: 1.0).animate(animation),
          alignment: pointsLeft ? Alignment.centerLeft : Alignment.bottomCenter,
          child: child,
        ),
      ),
      child: line == null
          ? const SizedBox(key: ValueKey('none'), height: 0)
          : Align(
              key: ValueKey(seq),
              alignment: pointsLeft ? Alignment.centerLeft : Alignment.center,
              child: Semantics(
                liveRegion: true,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 9,
                  ),
                  decoration: BoxDecoration(
                    color: sf.surfaceElevated,
                    borderRadius: BorderRadius.only(
                      topLeft: Radius.circular(pointsLeft ? 4 : 18),
                      topRight: const Radius.circular(18),
                      bottomLeft: const Radius.circular(18),
                      bottomRight: const Radius.circular(18),
                    ),
                    border: Border.all(color: AppColors.ink, width: 2.2),
                    boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(3, 3))],
                  ),
                  child: Text(
                    line,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    textAlign: pointsLeft ? TextAlign.start : TextAlign.center,
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: sf.ink,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ),
            ),
    );
  }
}

/// Animated equalizer shown while Zeno's voice plays.
class ZaynSoundBars extends StatefulWidget {
  const ZaynSoundBars({super.key, required this.active, this.animate = true});

  final bool active;
  final bool animate;

  @override
  State<ZaynSoundBars> createState() => _ZaynSoundBarsState();
}

class _ZaynSoundBarsState extends State<ZaynSoundBars>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  );

  @override
  void initState() {
    super.initState();
    _sync();
  }

  @override
  void didUpdateWidget(ZaynSoundBars old) {
    super.didUpdateWidget(old);
    _sync();
  }

  void _sync() {
    if (widget.active && widget.animate) {
      if (!_c.isAnimating) _c.repeat();
    } else {
      _c.stop();
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 5),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [AppColors.rose, AppColors.rose],
        ),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppColors.ink, width: 2),
        boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(2, 2))],
      ),
      child: AnimatedBuilder(
        animation: _c,
        builder: (context, _) => Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (var i = 0; i < 4; i++)
              Container(
                margin: EdgeInsets.only(left: i == 0 ? 0 : 2.5),
                width: 3,
                height:
                    5 +
                    9 *
                        (widget.animate
                            ? (0.5 +
                                      0.5 *
                                          math.sin(
                                            _c.value *
                                                    2 *
                                                    math.pi *
                                                    (i.isEven ? 2 : 3) +
                                                i * 1.3,
                                          ))
                                  .abs()
                            : const [0.4, 0.9, 0.6, 0.8][i]),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
