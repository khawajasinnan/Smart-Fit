import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// The 3D garments SmartFit shows (21 Nov 2026, the user's request: "3-D clothing references that
/// animate 360"). Each was modelled in code (tool/garments/studio.html, no downloaded models) and
/// rendered as a 360° turn of [Garment3D.frames] pictures in `assets/garments/<folder>/`.
enum Garment3D {
  kurta('kurta', 'Kurta with shalwar', 'kurta'),
  waistcoat('waistcoat', 'Kurta with a waistcoat', 'waistcoat'),
  kameez('kameez', 'Embroidered kameez with a dupatta', 'kameez'),
  shirt('shirt', 'Button-down shirt', 'shirt'),
  jeans('jeans', 'Straight jeans', 'jeans'),
  dressform('dressform', "A tailor's dress form with measuring tapes", 'dress form'),
  hairhead('hairhead', 'A styling head with a bob haircut', 'styling head');

  const Garment3D(this.folder, this.label, this.noun);

  final String folder;

  /// What it shows, for screen readers.
  final String label;

  /// Its short name, after a colour: "Maroon kameez".
  final String noun;

  static const int frames = 48;

  String frame(int i) => 'assets/garments/$folder/${(i % frames).toString().padLeft(2, '0')}.webp';
}

/// A garment turning a full 360° on its own; drag it sideways to turn it by hand (it carries on
/// with a little momentum, then goes back to its slow turn). Neighbouring frames are blended so
/// the turn looks smooth. With the OS "reduce motion" setting on it rests on a three-quarter view
/// and turns only when dragged.
class SFGarmentSpin extends StatefulWidget {
  const SFGarmentSpin({
    super.key,
    required this.garment,
    this.secondsPerTurn = 9,
    this.interactive = true,
    this.restFrame = 44,
    this.alignment = Alignment.center,
    this.semanticsLabel,
    this.tint,
  });

  final Garment3D garment;

  /// A colourway laid over the rendered turn (GarmentLook.filter); null = as rendered.
  final ColorFilter? tint;

  /// How long one full turn takes on its own.
  final double secondsPerTurn;

  /// Drag to turn. Off where the spin sits inside a tappable card.
  final bool interactive;

  /// The frame shown under reduce motion (44 of 48 = a three-quarter view).
  final int restFrame;
  final Alignment alignment;
  final String? semanticsLabel;

  @override
  State<SFGarmentSpin> createState() => _SFGarmentSpinState();
}

class _SFGarmentSpinState extends State<SFGarmentSpin> with SingleTickerProviderStateMixin {
  late final Ticker _ticker = createTicker(_tick);
  late final ValueNotifier<double> _pos = ValueNotifier(widget.restFrame.toDouble());
  Duration _last = Duration.zero;
  bool _dragging = false;

  /// Frames per second left over from a fling; decays back to the slow turn.
  double _fling = 0;
  bool _still = false;
  Garment3D? _cached;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _still = context.reduceMotion;
    if (_still) {
      if (_ticker.isActive) _ticker.stop();
    } else if (!_ticker.isActive) {
      _last = Duration.zero;
      _ticker.start();
    }
    if (_cached != widget.garment) {
      _cached = widget.garment;
      // decode every frame up front so the first turn doesn't stutter
      for (var i = 0; i < Garment3D.frames; i++) {
        precacheImage(AssetImage(widget.garment.frame(i)), context, onError: (_, _) {});
      }
    }
  }

  @override
  void didUpdateWidget(SFGarmentSpin old) {
    super.didUpdateWidget(old);
    if (old.garment != widget.garment) didChangeDependencies();
  }

  int _ticks = 0;
  bool _onScreen = true;

  /// Whether any of the spin is inside the window: one scrolled out of view stops redrawing
  /// (three spins and Zeno on Home are a lot for a cheap phone). Checked a few times a second.
  bool _visible() {
    if (_ticks++ % 12 != 0) return _onScreen;
    final box = context.findRenderObject();
    if (box is! RenderBox || !box.attached || !box.hasSize) return _onScreen = false;
    final rect = box.localToGlobal(Offset.zero) & box.size;
    final screen = Offset.zero & MediaQuery.sizeOf(context);
    return _onScreen = rect.overlaps(screen);
  }

  void _tick(Duration elapsed) {
    final dt = (elapsed - _last).inMicroseconds / 1e6;
    _last = elapsed;
    if (_dragging || dt <= 0 || dt > 0.25 || !_visible()) return;
    final auto = Garment3D.frames / widget.secondsPerTurn;
    if (_fling.abs() > auto) {
      _pos.value += _fling * dt;
      _fling *= math.exp(-dt * 2.6);
    } else {
      _fling = 0;
      _pos.value += auto * dt;
    }
  }

  void _drag(DragUpdateDetails d, double width) {
    _pos.value += d.delta.dx / math.max(width, 1) * Garment3D.frames;
  }

  void _release(DragEndDetails d, double width) {
    _dragging = false;
    _fling = ((d.primaryVelocity ?? 0) / math.max(width, 1) * Garment3D.frames).clamp(-90.0, 90.0);
  }

  @override
  void dispose() {
    _ticker.dispose();
    _pos.dispose();
    super.dispose();
  }

  Widget _frame(int i) => Image.asset(
    widget.garment.frame(i),
    gaplessPlayback: true,
    fit: BoxFit.contain,
    alignment: widget.alignment,
    filterQuality: FilterQuality.medium,
    errorBuilder: (_, _, _) => const SizedBox.shrink(),
  );

  @override
  Widget build(BuildContext context) {
    final turning = ValueListenableBuilder<double>(
      valueListenable: _pos,
      builder: (context, pos, _) {
        final i = pos.floor();
        final f = pos - i;
        return Stack(
          fit: StackFit.expand,
          children: [
            _frame(i),
            if (f > 0.04) Opacity(opacity: f, child: _frame(i + 1)),
          ],
        );
      },
    );
    final picture = widget.tint == null ? turning : ColorFiltered(colorFilter: widget.tint!, child: turning);
    final label = widget.semanticsLabel ?? '${widget.garment.label}, turning in 3D';
    if (!widget.interactive) return Semantics(image: true, label: label, excludeSemantics: true, child: picture);
    return LayoutBuilder(
      builder: (context, c) => Semantics(
        image: true,
        label: '$label. Drag sideways to turn it.',
        excludeSemantics: true,
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onHorizontalDragStart: (_) => _dragging = true,
          onHorizontalDragUpdate: (d) => _drag(d, c.maxWidth),
          onHorizontalDragEnd: (d) => _release(d, c.maxWidth),
          onHorizontalDragCancel: () => _dragging = false,
          child: picture,
        ),
      ),
    );
  }
}

/// A garment on a stage: a deep plum-to-rose backdrop with a soft spotlight and a floor shadow,
/// the garment turning on it. Used on the landing page and the Home cards.
class SFGarmentStage extends StatelessWidget {
  const SFGarmentStage({
    super.key,
    required this.garment,
    this.interactive = false,
    this.garmentAlignment = Alignment.center,
    this.garmentWidthFactor = 1,
    this.garmentPadding = const EdgeInsets.fromLTRB(0, 14, 0, 10),
    this.secondsPerTurn = 9,
    this.spotlight = const Alignment(0, -0.2),
    this.tint,
    this.semanticsLabel,
  });

  final Garment3D garment;
  final bool interactive;

  /// A colourway (GarmentLook.filter) and what to call it ("Maroon kameez, turning in 3D").
  final ColorFilter? tint;
  final String? semanticsLabel;
  final Alignment garmentAlignment;

  /// How much of the stage's width the garment may use (the rest stays free for text).
  final double garmentWidthFactor;
  final EdgeInsets garmentPadding;
  final double secondsPerTurn;
  final Alignment spotlight;

  /// The stage colours: the same in both themes (it is a lit set, not a surface).
  // the logo pink stage (1 Dec 2026; was the brand purple): ink text and marks go on it
  // white stage with the ink outline (unslop, 1 Dec 2026: big pink blocks made everything shout)
  // 2 Dec 2026, the user: creamy light green wherever there was white; in the dark theme a muted sage
  // (a white stage glared on the dark page; the ink drawings still read on it)
  static const Color plum = Color(0xFFF7FBEF);
  static const Color wine = Color(0xFFEAF2DC);
  static const Color plumDark = Color(0xFFC3CDB3);
  static const Color wineDark = Color(0xFFB2BDA1);

  /// The stage's two colours for this theme (light: cream green; dark: muted sage).
  static (Color, Color) colours(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? (plumDark, wineDark) : (plum, wine);

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: RadialGradient(
          center: spotlight,
          radius: 1.1,
          colors: [colours(context).$2, colours(context).$1],
          stops: const [0, 0.85],
        ),
      ),
      child: Stack(
        fit: StackFit.expand,
        children: [
          // the floor shadow under the garment
          Align(
            alignment: Alignment(garmentAlignment.x, 0.96),
            child: FractionallySizedBox(
              widthFactor: 0.42 * garmentWidthFactor,
              heightFactor: 0.07,
              child: const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: RadialGradient(colors: [Color(0x66000000), Color(0x00000000)]),
                ),
              ),
            ),
          ),
          Align(
            alignment: garmentAlignment,
            child: FractionallySizedBox(
              widthFactor: garmentWidthFactor,
              child: Padding(
                padding: garmentPadding,
                child: SFGarmentSpin(
                  garment: garment,
                  interactive: interactive,
                  secondsPerTurn: secondsPerTurn,
                  alignment: Alignment.bottomCenter,
                  tint: tint,
                  semanticsLabel: semanticsLabel,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
