import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// One answer in a guided step.
@immutable
class GuideOption {
  const GuideOption(this.label, this.icon, this.words);

  final String label;
  final IconData icon;

  /// How the answer reads in the message sent to the stylist.
  final String words;
}

@immutable
class GuideStep {
  const GuideStep({
    required this.key,
    required this.question,
    required this.icon,
    required this.options,
    this.more = const [],
    this.grid = false,
  });

  final String key;
  final String question;
  final IconData icon;
  final List<GuideOption> options;

  /// Shown after "More options".
  final List<GuideOption> more;

  /// Chips in a grid (style, budget) instead of full-width rows (occasion).
  final bool grid;
}

/// The guided start of a new chat (25 Nov 2026, the user's UI image): "What's the occasion?" with
/// tap-to-answer rows, then the style, then the budget, with Next and Skip; typing works any time.
const List<GuideStep> guideSteps = [
  GuideStep(
    key: 'occasion',
    question: "What's the occasion?",
    icon: Icons.checkroom_rounded,
    options: [
      GuideOption('Work / College', Icons.work_rounded, 'work or college'),
      GuideOption('Party / Event', Icons.celebration_rounded, 'a party or event'),
      GuideOption('Gym / Sports', Icons.fitness_center_rounded, 'the gym or sports'),
      GuideOption('Casual / Daily Wear', Icons.weekend_rounded, 'casual daily wear'),
      GuideOption('Other', Icons.nightlight_round, ''),
    ],
    more: [
      GuideOption('Wedding / Mehndi', Icons.favorite_rounded, 'a wedding or mehndi'),
      GuideOption('Eid / Festive', Icons.nightlight_round, 'Eid or a festive day'),
      GuideOption('Dinner / Date night', Icons.restaurant_rounded, 'a dinner or date night'),
    ],
  ),
  GuideStep(
    key: 'style',
    question: "What's your style?",
    icon: Icons.style_rounded,
    grid: true,
    options: [
      GuideOption('Trendy', Icons.trending_up_rounded, 'trendy'),
      GuideOption('Classic', Icons.diamond_outlined, 'classic'),
      GuideOption('Minimal', Icons.crop_square_rounded, 'minimal'),
      GuideOption('Sporty', Icons.directions_run_rounded, 'sporty'),
      GuideOption('Eastern', Icons.mosque_rounded, 'Eastern / traditional'),
      GuideOption('Western', Icons.checkroom_rounded, 'Western'),
    ],
  ),
  GuideStep(
    key: 'budget',
    question: "What's your budget?",
    icon: Icons.payments_rounded,
    grid: true,
    options: [
      GuideOption('Under 3,000', Icons.savings_rounded, 'under 3000 PKR'),
      GuideOption('3,000 - 6,000', Icons.savings_rounded, 'between 3000 and 6000 PKR'),
      GuideOption('6,000 - 10,000', Icons.savings_rounded, 'between 6000 and 10000 PKR'),
      GuideOption('10,000+', Icons.savings_rounded, 'above 10000 PKR'),
      // the words matter: the stylist searches only once a budget, or "any budget", is given (2 Dec 2026)
      GuideOption('Any budget', Icons.all_inclusive_rounded, 'any budget'),
    ],
  ),
];

/// The message the answers make ("I need a trendy outfit for a party or event, budget under 3000
/// PKR."); null when nothing useful was chosen.
String? guideMessage(Map<String, GuideOption> answers) {
  final occasion = answers['occasion']?.words ?? '';
  final style = answers['style']?.words ?? '';
  final budget = answers['budget']?.words ?? '';
  if (occasion.isEmpty && style.isEmpty && (budget.isEmpty || budget == 'any budget')) return null;
  final b = StringBuffer('I need ');
  b.write(style.isEmpty ? 'an outfit' : '${RegExp('^[aeiouAEIOU]').hasMatch(style) ? 'an' : 'a'} $style outfit');
  if (occasion.isNotEmpty) b.write(' for $occasion');
  if (budget.isNotEmpty) b.write(budget == 'any budget' ? ', any budget' : ', budget $budget');
  b.write('. Please show me options.');
  return b.toString();
}

/// The steps as glass cards with Next / Skip. [onDone] gets the composed message (null: skipped
/// everything: the user types instead).
class GuidedStyleFlow extends StatefulWidget {
  const GuidedStyleFlow({super.key, required this.onDone, this.steps = guideSteps, this.onAnswer});

  final ValueChanged<String?> onDone;
  final List<GuideStep> steps;

  /// Each answer as it is confirmed with Next (the chat saves the occasion right away, 30 Nov 2026).
  final void Function(String key, GuideOption option)? onAnswer;

  @override
  State<GuidedStyleFlow> createState() => _GuidedStyleFlowState();
}

class _GuidedStyleFlowState extends State<GuidedStyleFlow> {
  int _step = 0;
  bool _more = false;
  final Map<String, GuideOption> _answers = {};

  GuideStep get _current => widget.steps[_step];

  void _next() {
    HapticFeedback.selectionClick();
    final answer = _answers[_current.key];
    if (answer != null) widget.onAnswer?.call(_current.key, answer);
    if (_step + 1 < widget.steps.length) {
      setState(() {
        _step++;
        _more = false;
      });
    } else {
      widget.onDone(guideMessage(_answers));
    }
  }

  void _skip() {
    _answers.remove(_current.key);
    if (_step == 0) {
      widget.onDone(null); // skipped at the start: the user would rather type
    } else {
      _next();
    }
  }

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final step = _current;
    final chosen = _answers[step.key];
    final options = [...step.options, if (_more) ...step.more];
    return AnimatedSwitcher(
      duration: context.reduceMotion ? Duration.zero : const Duration(milliseconds: 260),
      child: Column(
        key: ValueKey(step.key),
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // the question card
          Container(
            padding: const EdgeInsets.fromLTRB(16, 14, 14, 14),
            decoration: _box(sf.surfaceElevated),
            child: Row(
              children: [
                Icon(step.icon, size: 34, color: sf.ink),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(step.question,
                          style: context.tt.titleMedium?.copyWith(fontWeight: FontWeight.w700, color: sf.ink)),
                      const SizedBox(height: 2),
                      Text('(Choose one)  ·  ${_step + 1} of ${widget.steps.length}',
                          style: context.tt.labelSmall?.copyWith(color: sf.textMuted, letterSpacing: 0)),
                    ],
                  ),
                ),
                Icon(Icons.chevron_right_rounded, size: 26, color: sf.ink),
              ],
            ),
          ),
          const SizedBox(height: 10),
          if (step.grid)
            Wrap(
              spacing: 10,
              runSpacing: 12,
              children: [for (final o in options) _chip(o, chosen == o)],
            )
          else
            for (final o in options) Padding(padding: const EdgeInsets.only(bottom: 10), child: _row(o, chosen == o)),
          if (!_more && step.more.isNotEmpty)
            Center(
              child: TextButton.icon(
                onPressed: () => setState(() => _more = true),
                icon: const Icon(Icons.expand_more_rounded),
                label: const Text('More options'),
              ),
            ),
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                child: _NextButton(
                  enabled: chosen != null,
                  label: _step + 1 == widget.steps.length ? 'Show outfits' : 'Next',
                  onTap: _next,
                ),
              ),
              const SizedBox(width: 14),
              TextButton(
                onPressed: _skip,
                child: Text('Skip',
                    style: context.tt.titleMedium?.copyWith(
                        color: sf.ink,
                        fontWeight: FontWeight.w700,
                        decoration: TextDecoration.underline,
                        decorationThickness: 2,
                        decorationColor: sf.ink)),
              ),
            ],
          ),
        ],
      ),
    );
  }

  void _pick(GuideOption o) {
    HapticFeedback.selectionClick();
    setState(() => _answers[_current.key] = o);
  }

  /// The neo-brutalist box: a solid fill, a thick ink outline and a hard ink shadow.
  static BoxDecoration _box(Color fill, {double shadow = 4}) => BoxDecoration(
        color: fill,
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
        boxShadow: shadow > 0 ? [BoxShadow(color: AppColors.ink, offset: Offset(shadow, shadow))] : const [],
      );

  Widget _row(GuideOption o, bool selected) {
    final sf = context.sf;
    return Semantics(
      button: true,
      selected: selected,
      child: GestureDetector(
        onTap: () => _pick(o),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 140),
          transform: Matrix4.translationValues(selected ? 2 : 0, selected ? 2 : 0, 0),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: _box(selected ? AppColors.rose : sf.surfaceElevated, shadow: selected ? 2 : 4),
          child: Row(
            children: [
              Icon(o.icon, size: 26, color: sf.ink),
              const SizedBox(width: 16),
              Expanded(
                child: Text(o.label,
                    style: context.tt.bodyLarge?.copyWith(
                        color: selected ? AppColors.ink : sf.ink, fontWeight: FontWeight.w600)),
              ),
              Icon(selected ? Icons.check_rounded : Icons.chevron_right_rounded,
                  size: 24, color: selected ? AppColors.ink : sf.ink),
            ],
          ),
        ),
      ),
    );
  }

  Widget _chip(GuideOption o, bool selected) {
    final sf = context.sf;
    return Semantics(
      button: true,
      selected: selected,
      child: GestureDetector(
        onTap: () => _pick(o),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 140),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
          decoration: _box(selected ? sf.brand : sf.surfaceElevated, shadow: selected ? 2 : 3),
          child: Text(o.label,
              style: context.tt.labelLarge
                  ?.copyWith(color: sf.ink, fontWeight: FontWeight.w700)), // ink on the pink selection too
        ),
      ),
    );
  }
}

/// The purple "Next →" button of the reference picture (ink outline, hard shadow).
class _NextButton extends StatelessWidget {
  const _NextButton({required this.enabled, required this.label, required this.onTap});

  final bool enabled;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    return Opacity(
      opacity: enabled ? 1 : 0.45,
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: enabled ? onTap : null,
          borderRadius: BorderRadius.circular(AppRadius.md),
          child: Ink(
            height: 56,
            decoration: BoxDecoration(
              color: sf.brand,
              borderRadius: BorderRadius.circular(AppRadius.md),
              border: Border.all(color: AppColors.ink, width: AppBorders.width),
              boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(4, 4))],
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(label,
                    style: context.tt.titleLarge?.copyWith(color: sf.onBrand, fontWeight: FontWeight.w700)),
                const SizedBox(width: 10),
                Icon(Icons.arrow_forward_rounded, color: sf.onBrand),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The greeting card of a new chat (the user's image): "Hey there!", "I'm your SmartFit Stylist!" with
/// SmartFit in violet, and the first line.
class StylistGreetingCard extends StatelessWidget {
  const StylistGreetingCard({super.key, required this.name, required this.body});

  final String name;
  final String body;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final title = context.tt.titleLarge?.copyWith(fontWeight: FontWeight.w700, color: sf.ink, height: 1.25);
    return Container(
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 18),
      decoration: BoxDecoration(
        color: sf.surfaceElevated,
        borderRadius: const BorderRadius.only(
          topLeft: Radius.circular(4),
          topRight: Radius.circular(20),
          bottomLeft: Radius.circular(20),
          bottomRight: Radius.circular(20),
        ),
        border: Border.all(color: AppColors.ink, width: AppBorders.width),
        boxShadow: const [BoxShadow(color: AppColors.ink, offset: Offset(4, 4))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Hey there!', style: title?.copyWith(fontSize: 26)),
          Text.rich(
            TextSpan(children: [
              TextSpan(text: "I'm $name, your "),
              TextSpan(text: 'SmartFit', style: TextStyle(color: sf.highlight)),
              const TextSpan(text: ' Stylist!'),
            ]),
            style: title,
          ),
          const SizedBox(height: 8),
          Text(body, style: context.tt.bodyMedium?.copyWith(color: sf.textMuted, height: 1.45)),
        ],
      ),
    );
  }
}
