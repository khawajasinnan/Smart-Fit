import 'dart:async';

import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/constants/app_text_styles.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// The quotes at the top of Home (3 Dec 2026, the user: "add more quotes in the top of the home page and
/// use pink neon and purple colour to highlight some words"). In each quote `*word*` is marked in neon
/// pink (a highlighter block behind ink text) and `_word_` is written in purple.
const List<String> kHomeQuotes = [
  'Dress like you already *own* the _room_.',
  'Your outfit speaks before *you* do. Make it say something _good_.',
  'Style is a way to say who you are *without* _speaking_.',
  'Fashion fades, *style* is _forever_.',
  'Confidence is the best *outfit*. Wear it _daily_.',
  'Life is too short for *boring* _clothes_.',
  'One good *kurta* can fix a whole _Friday_.',
  'Eid fits are planned *weeks* ahead. Start _today_.',
  'When in doubt, wear *black* and walk like a _hero_.',
  'A good *fit* is the cheapest _upgrade_.',
  'Mehndi mood: *colour* first, _questions_ later.',
  'Dress for the day you *want*, not the day you _have_.',
  'Simple is *sexy*. Clean lines, _clean_ mind.',
  'Shoes clean, *fit* sharp, _vibe_ unbothered.',
  'You are not *overdressed*. Everyone else is _underdressed_.',
  'Chai in one hand, *style* in the _other_.',
  'Good *colours* near your face make your skin _glow_.',
  'Your wardrobe is *full*. Your ideas just need a _stylist_.',
  'Iron the *shirt*. It changes _everything_.',
  'Wedding season is a *marathon*, not a _sprint_.',
  'Mix *eastern* and _western_. Rules are optional.',
  'Fit first, *brand* _second_.',
  'Today is a good day for a *new* _look_.',
  "Try it on *before* you buy. That's what I'm _here_ for.",
];

/// The quote card: one quote at a time, a new one every few seconds or on a tap.
class HomeQuoteCard extends StatefulWidget {
  const HomeQuoteCard({super.key, this.quotes = kHomeQuotes, this.every = const Duration(seconds: 7)});

  final List<String> quotes;
  final Duration every;

  @override
  State<HomeQuoteCard> createState() => _HomeQuoteCardState();
}

class _HomeQuoteCardState extends State<HomeQuoteCard> {
  // a different first quote each day
  late int _i = DateTime.now().difference(DateTime(2026)).inDays % widget.quotes.length;
  Timer? _timer;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _timer?.cancel();
    if (!MediaQuery.of(context).disableAnimations) {
      _timer = Timer.periodic(widget.every, (_) => _next());
    }
  }

  void _next() {
    if (mounted) setState(() => _i = (_i + 1) % widget.quotes.length);
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final quote = widget.quotes[_i];
    return Semantics(
      button: true,
      label: 'Quote: ${plainQuote(quote)}. Tap for another.',
      excludeSemantics: true,
      child: GestureDetector(
        onTap: _next,
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
          decoration: BoxDecoration(
            color: sf.surfaceElevated,
            borderRadius: BorderRadius.circular(AppRadius.lg),
            border: Border.all(color: AppColors.ink, width: AppBorders.width),
            boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(4, 4))],
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('“', style: AppTextStyles.headlineMd.copyWith(
                  fontSize: 40, height: 0.9, color: AppColors.neonPink, fontWeight: FontWeight.w900)),
              const SizedBox(width: 6),
              Expanded(
                child: AnimatedSwitcher(
                  duration: const Duration(milliseconds: 350),
                  transitionBuilder: (child, a) => FadeTransition(
                    opacity: a,
                    child: SlideTransition(
                      position: Tween(begin: const Offset(0, 0.15), end: Offset.zero).animate(a),
                      child: child,
                    ),
                  ),
                  child: Align(
                    key: ValueKey(_i),
                    alignment: Alignment.centerLeft,
                    child: Text.rich(
                      quoteSpan(context, quote),
                      style: AppTextStyles.titleMd.copyWith(
                          fontWeight: FontWeight.w700, height: 1.35, color: sf.ink),
                    ),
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

/// The quote with its marks removed (for screen readers).
String plainQuote(String q) => q.replaceAll('*', '').replaceAll('_', '');

/// The quote as text: `*word*` on a neon pink marker, `_word_` in purple (lighter on the dark theme).
TextSpan quoteSpan(BuildContext context, String quote) {
  final purple = context.isDark ? AppColors.purpleDark : AppColors.purpleLight;
  final spans = <InlineSpan>[];
  final re = RegExp(r'\*([^*]+)\*|_([^_]+)_');
  var at = 0;
  for (final m in re.allMatches(quote)) {
    if (m.start > at) spans.add(TextSpan(text: quote.substring(at, m.start)));
    if (m.group(1) != null) {
      spans.add(TextSpan(
        text: ' ${m.group(1)} ',
        style: const TextStyle(color: AppColors.ink, backgroundColor: AppColors.neonPink, fontWeight: FontWeight.w800),
      ));
    } else {
      spans.add(TextSpan(text: m.group(2), style: TextStyle(color: purple, fontWeight: FontWeight.w800)));
    }
    at = m.end;
  }
  if (at < quote.length) spans.add(TextSpan(text: quote.substring(at)));
  return TextSpan(children: spans);
}
