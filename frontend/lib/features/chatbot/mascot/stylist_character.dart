import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';

import 'zayn_mood.dart';

/// A little sign beside the character for a mood (the user's images: a "?" for thinking, "!" for
/// excited, a heart, a star for a wink, a swirl for confused).
enum PoseSign { none, question, exclaim, heart }

@immutable
class StylistPose {
  const StylistPose(this.asset, this.sign);

  final String asset;
  final PoseSign sign;
}

const _v3 = 'assets/mascot/v3';

/// The stylist's picture and sign for a mood (30 Nov 2026: Zeno and Aiza in the neo-brutalist comic
/// style, 8 poses each, approved by the user): present, wave, think, listen, excited, wink (thumbs up),
/// love (heart hands), confused.
StylistPose poseFor(Stylist stylist, ZaynMood mood) {
  final sign = switch (mood) {
    ZaynMood.thinking || ZaynMood.measure || ZaynMood.surprised => PoseSign.question,
    ZaynMood.excited || ZaynMood.clap || ZaynMood.dance || ZaynMood.laugh || ZaynMood.spin => PoseSign.exclaim,
    ZaynMood.love || ZaynMood.kiss => PoseSign.heart,
    // no stars, swirls or sparkles (1 Dec 2026, the user's request: less decoration)
    _ => PoseSign.none,
  };
  final pose = switch (mood) {
    ZaynMood.hello => 'wave',
    ZaynMood.listening || ZaynMood.yawn => 'listen',
    ZaynMood.thinking || ZaynMood.surprised || ZaynMood.measure => 'think',
    ZaynMood.excited || ZaynMood.clap || ZaynMood.dance || ZaynMood.laugh || ZaynMood.spin => 'excited',
    ZaynMood.happy || ZaynMood.proud || ZaynMood.thumbsup || ZaynMood.nod || ZaynMood.bow || ZaynMood.wink ||
    ZaynMood.sassy || ZaynMood.cool || ZaynMood.point || ZaynMood.snap || ZaynMood.hairflip || ZaynMood.vogue ||
    ZaynMood.selfie || ZaynMood.strut => 'wink',
    ZaynMood.love || ZaynMood.kiss => 'love',
    ZaynMood.confused || ZaynMood.shrug || ZaynMood.eyeroll || ZaynMood.facepalm || ZaynMood.headshake ||
    ZaynMood.sad => 'confused',
    _ => 'present',
  };
  final who = stylist == Stylist.aiza ? 'aiza' : 'zeno';
  return StylistPose('$_v3/${who}_$pose.webp', sign);
}

/// How the new pose moves in for a mood (both stylists): a hop for joy, a tilt for confusion, a lean
/// for a wink, a sway while thinking, otherwise a gentle float with a pop.
enum _Move { float, hop, tilt, lean, sway }

_Move _moveFor(ZaynMood mood) => switch (mood) {
      ZaynMood.excited || ZaynMood.clap || ZaynMood.dance || ZaynMood.laugh || ZaynMood.spin || ZaynMood.happy ||
      ZaynMood.proud || ZaynMood.thumbsup || ZaynMood.nod => _Move.hop,
      ZaynMood.confused || ZaynMood.shrug || ZaynMood.eyeroll || ZaynMood.facepalm || ZaynMood.headshake ||
      ZaynMood.sad => _Move.tilt,
      ZaynMood.wink || ZaynMood.sassy || ZaynMood.cool || ZaynMood.point || ZaynMood.snap || ZaynMood.hairflip ||
      ZaynMood.vogue || ZaynMood.selfie || ZaynMood.strut || ZaynMood.love || ZaynMood.kiss => _Move.lean,
      ZaynMood.thinking || ZaynMood.listening || ZaynMood.measure || ZaynMood.surprised || ZaynMood.yawn => _Move.sway,
      _ => _Move.float,
    };

/// The stylist on screen (Zeno or Aiza): the pose for the mood on a flat pink disc with twinkling ink
/// sparkles, floating gently; a new mood bounces in, its sign pops up beside the
/// head, and a glow pulses while the voice plays. Everything stands still under reduced motion.
class StylistCharacter extends StatefulWidget {
  const StylistCharacter({
    super.key,
    required this.stylist,
    required this.mood,
    this.seq = 0,
    this.speaking = false,
    this.active = true,
    this.glow = true,
  });

  final Stylist stylist;
  final ZaynMood mood;

  /// Increases on every reaction (ZaynState.seq), so the same mood twice bounces again.
  final int seq;
  final bool speaking;

  /// False while the chat is off screen: the animations stop.
  final bool active;
  final bool glow;

  @override
  State<StylistCharacter> createState() => _StylistCharacterState();
}

class _StylistCharacterState extends State<StylistCharacter> with TickerProviderStateMixin {
  late final AnimationController _idle = AnimationController(vsync: this, duration: const Duration(milliseconds: 3600));
  late final AnimationController _react = AnimationController(vsync: this, duration: const Duration(milliseconds: 900));
  bool _reduced = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _reduced = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    _sync();
  }

  @override
  void didUpdateWidget(StylistCharacter old) {
    super.didUpdateWidget(old);
    if (old.seq != widget.seq || old.mood != widget.mood || old.stylist != widget.stylist) {
      if (!_reduced) _react.forward(from: 0);
    }
    _sync();
  }

  void _sync() {
    if (_reduced || !widget.active) {
      _idle.stop();
    } else if (!_idle.isAnimating) {
      _idle.repeat();
    }
  }

  @override
  void dispose() {
    _idle.dispose();
    _react.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pose = poseFor(widget.stylist, widget.mood);
    final move = _moveFor(widget.mood);
    return LayoutBuilder(
      builder: (context, c) {
        final size = c.biggest;
        return AnimatedBuilder(
          animation: Listenable.merge([_idle, _react]),
          builder: (context, _) {
            final t = _idle.value * 2 * math.pi;
            final r = Curves.easeOut.transform(_react.value);
            final kick = _react.isAnimating ? math.sin(r * math.pi) : 0.0; // 0 -> 1 -> 0
            final bob = _reduced ? 0.0 : math.sin(t) * size.height * 0.012;
            var dy = bob, angle = 0.0, scale = 1.0;
            switch (move) {
              case _Move.hop:
                dy -= kick * size.height * 0.07;
              case _Move.tilt:
                angle = -0.07 * kick;
              case _Move.lean:
                angle = 0.05 * kick;
                scale = 1 + 0.03 * kick;
              case _Move.sway:
                angle = _reduced ? 0 : math.sin(t) * 0.02;
              case _Move.float:
                scale = 1 + 0.035 * kick; // the new pose pops in
            }
            final pulse = widget.speaking && !_reduced ? 0.5 + 0.5 * math.sin(t * 6) : 0.0;
            return Stack(
              clipBehavior: Clip.none,
              alignment: Alignment.bottomCenter,
              children: [
                if (widget.glow) Positioned.fill(child: _Glow(t: t, pulse: pulse, reduced: _reduced)),
                Transform.translate(
                  offset: Offset(0, dy),
                  child: Transform.rotate(
                    angle: angle,
                    alignment: Alignment.bottomCenter,
                    child: Transform.scale(
                      scale: scale,
                      alignment: Alignment.bottomCenter,
                      child: AnimatedSwitcher(
                        duration: _reduced ? Duration.zero : const Duration(milliseconds: 280),
                        child: Image.asset(
                          pose.asset,
                          key: ValueKey(pose.asset),
                          fit: BoxFit.contain,
                          alignment: Alignment.bottomCenter,
                          filterQuality: FilterQuality.medium,
                          excludeFromSemantics: true,
                          errorBuilder: (_, _, _) => const SizedBox.shrink(),
                        ),
                      ),
                    ),
                  ),
                ),
                if (pose.sign != PoseSign.none)
                  Positioned(
                    right: size.width * 0.04,
                    top: size.height * 0.04,
                    child: Opacity(
                      opacity: _react.isAnimating ? r.clamp(0.0, 1.0) : 1,
                      child: Transform.scale(
                        scale: 0.6 + 0.4 * (_react.isAnimating ? Curves.elasticOut.transform(_react.value) : 1),
                        child: Transform.translate(
                          offset: Offset(0, _reduced ? 0 : math.sin(t * 2) * 3),
                          child: _Sign(sign: pose.sign, size: math.max(18, size.shortestSide * 0.13)),
                        ),
                      ),
                    ),
                  ),
              ],
            );
          },
        );
      },
    );
  }
}

/// The flat pink disc behind the character (no sparkles since 1 Dec 2026).
class _Glow extends StatelessWidget {
  const _Glow({required this.t, required this.pulse, required this.reduced});

  final double t;
  final double pulse;
  final bool reduced;

  @override
  Widget build(BuildContext context) {
    return IgnorePointer(child: CustomPaint(painter: _GlowPainter(t, pulse, reduced)));
  }
}

class _GlowPainter extends CustomPainter {
  _GlowPainter(this.t, this.pulse, this.reduced);

  final double t;
  final double pulse;
  final bool reduced;

  @override
  void paint(Canvas canvas, Size size) {
    // neo-brutalism (30 Nov 2026): a flat hot-pink disc with a hard ink shadow and outline (it swells a
    // little while the stylist speaks)
    final c = Offset(size.width / 2, size.height * 0.55);
    final r = size.shortestSide * (0.44 + 0.03 * pulse);
    canvas.drawCircle(c + const Offset(5, 5), r, Paint()..color = AppColors.ink);
    canvas.drawCircle(c, r, Paint()..color = AppColors.surfaceRaised);
    canvas.drawCircle(
      c,
      r,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..color = AppColors.ink,
    );
  }

  @override
  bool shouldRepaint(_GlowPainter old) => old.t != t || old.pulse != pulse;
}

class _Sign extends StatelessWidget {
  const _Sign({required this.sign, required this.size});

  final PoseSign sign;
  final double size;

  @override
  Widget build(BuildContext context) {
    TextStyle text(Color c) => TextStyle(fontSize: size, fontWeight: FontWeight.w700, color: c, height: 1);
    return switch (sign) {
      PoseSign.question => Text('?', style: text(AppColors.rose)),
      PoseSign.exclaim => Text('!', style: text(AppColors.rose)),
      PoseSign.heart => Icon(Icons.favorite_rounded, size: size, color: AppColors.rose),
      PoseSign.none => const SizedBox.shrink(),
    };
  }
}
