import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:flutter/services.dart';
import 'package:smartfit/core/theme/app_tokens.dart';
import 'package:smartfit/core/theme/sf_colors.dart';
import 'package:smartfit/shared_widgets/zayn_avatar.dart';

/// The floating navigation bar (redesigned 21 Nov 2026).
///
/// Tabs: Home · Try-On · Hair | AI Stylist (Zeno, raised in the exact centre)
/// | Saved · Profile. Index == shell branch (app_router.dart): 0 Home, 1 Try-On,
/// 2 Hair, 3 Stylist, 4 Saved, 5 Profile. A rose pill slides under the active tab;
/// Zeno's ring breathes gently (still under reduce motion).
class SFBottomNavBar extends StatefulWidget {
  const SFBottomNavBar({super.key, required this.currentIndex, required this.onTap});

  final int currentIndex;
  final ValueChanged<int> onTap;

  @override
  State<SFBottomNavBar> createState() => _SFBottomNavBarState();
}

class _NavItem {
  const _NavItem(this.icon, this.activeIcon, this.label);
  final IconData icon;
  final IconData activeIcon;
  final String label;
}

const _items = [
  _NavItem(Icons.home_outlined, Icons.home_rounded, 'Home'),
  _NavItem(Icons.checkroom_outlined, Icons.checkroom_rounded, 'Try-On'),
  _NavItem(Icons.face_retouching_natural_outlined, Icons.face_retouching_natural, 'Hair'),
  _NavItem(Icons.chat_bubble_outline_rounded, Icons.chat_bubble_rounded, 'Stylist'),
  _NavItem(Icons.favorite_border_rounded, Icons.favorite_rounded, 'Saved'),
  _NavItem(Icons.person_outline_rounded, Icons.person_rounded, 'Profile'),
];

/// Zeno's tab (the round centre button).
const int kStylistTab = 3;
const double _centreWidth = 68;
const double _barHeight = 68;
const double _pillWidth = 46;
const double _pillHeight = 30;

class _SFBottomNavBarState extends State<SFBottomNavBar> with SingleTickerProviderStateMixin {
  late final AnimationController _breath = AnimationController(vsync: this, duration: const Duration(milliseconds: 2600));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (context.reduceMotion) {
      _breath.stop();
    } else if (!_breath.isAnimating) {
      _breath.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _breath.dispose();
    super.dispose();
  }

  void _tap(int index) {
    HapticFeedback.selectionClick();
    widget.onTap(index);
  }

  /// Left edge of the sliding pill under tab [i] (not the centre tab).
  double _pillLeft(int i, double width) {
    final side = (width - _centreWidth) / 2;
    if (i < kStylistTab) {
      final w = side / kStylistTab;
      return i * w + (w - _pillWidth) / 2;
    }
    final right = _items.length - kStylistTab - 1;
    final w = side / right;
    return side + _centreWidth + (i - kStylistTab - 1) * w + (w - _pillWidth) / 2;
  }

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final bottomInset = MediaQuery.paddingOf(context).bottom;
    final still = context.reduceMotion;
    final onCentre = widget.currentIndex == kStylistTab;
    return Padding(
      padding: EdgeInsets.fromLTRB(AppSpace.md, 0, AppSpace.md, bottomInset > 0 ? bottomInset : AppSpace.sm),
      child: SizedBox(
        height: _barHeight + 14, // room for Zeno's raised button
        child: Stack(
          clipBehavior: Clip.none,
          alignment: Alignment.bottomCenter,
          children: [
            // the bar
            Container(
              height: _barHeight,
              decoration: BoxDecoration(
                color: sf.navFill,
                borderRadius: BorderRadius.circular(AppRadius.xl - 6),
                // neo-brutalism (30 Nov 2026): ink outline and a hard ink shadow
                border: Border.all(color: sf.navBorder, width: AppBorders.width),
                boxShadow: const [
                  BoxShadow(color: AppColors.ink, offset: Offset(4, 4)),
                ],
              ),
              child: LayoutBuilder(
                builder: (context, c) => Stack(
                  children: [
                    // the pill that slides to the active tab
                    AnimatedPositioned(
                      duration: still ? Duration.zero : const Duration(milliseconds: 420),
                      curve: Curves.easeOutBack,
                      left: _pillLeft(onCentre ? 0 : widget.currentIndex, c.maxWidth),
                      top: 9,
                      width: _pillWidth,
                      height: _pillHeight,
                      child: AnimatedOpacity(
                        duration: AppDurations.fast,
                        opacity: onCentre ? 0 : 1,
                        child: DecoratedBox(
                          decoration: BoxDecoration(
                            color: context.cs.primaryContainer,
                            borderRadius: AppRadius.pillAll,
                          ),
                        ),
                      ),
                    ),
                    Row(
                      children: [
                        Expanded(child: Row(children: [for (var i = 0; i < kStylistTab; i++) _tab(i)])),
                        const SizedBox(width: _centreWidth),
                        Expanded(child: Row(children: [for (var i = kStylistTab + 1; i < _items.length; i++) _tab(i)])),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            // Zeno, raised in the centre
            Positioned(
              top: 0,
              child: _CenterButton(active: onCentre, breath: _breath, onTap: () => _tap(kStylistTab)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _tab(int i) => Expanded(
    child: _NavTab(item: _items[i], active: widget.currentIndex == i, onTap: () => _tap(i)),
  );
}

class _NavTab extends StatelessWidget {
  const _NavTab({required this.item, required this.active, required this.onTap});

  final _NavItem item;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final sf = context.sf;
    final color = active ? sf.highlight : sf.textMuted;
    return Semantics(
      selected: active,
      button: true,
      label: item.label,
      excludeSemantics: true,
      child: InkResponse(
        onTap: onTap,
        radius: 30,
        highlightShape: BoxShape.circle,
        child: SizedBox(
          height: _barHeight,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              SizedBox(
                height: _pillHeight,
                child: Center(
                  child: AnimatedScale(
                    scale: active ? 1.12 : 1,
                    duration: AppDurations.base,
                    curve: AppCurves.playful,
                    child: AnimatedSwitcher(
                      duration: AppDurations.fast,
                      child: Icon(active ? item.activeIcon : item.icon, key: ValueKey(active), size: 22, color: color),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 2),
              FittedBox(
                fit: BoxFit.scaleDown,
                child: AnimatedDefaultTextStyle(
                  duration: AppDurations.base,
                  style: context.tt.labelSmall!.copyWith(
                    color: color,
                    letterSpacing: 0.2,
                    fontSize: 10.5,
                    fontWeight: active ? FontWeight.w700 : FontWeight.w500,
                  ),
                  child: Text(item.label, maxLines: 1),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CenterButton extends StatelessWidget {
  const _CenterButton({required this.active, required this.breath, required this.onTap});

  final bool active;
  final Animation<double> breath;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      selected: active,
      button: true,
      label: 'AI Stylist',
      excludeSemantics: true,
      child: GestureDetector(
        onTap: onTap,
        behavior: HitTestBehavior.opaque,
        child: SizedBox(
          width: _centreWidth,
          height: _centreWidth,
          child: Center(
            child: AnimatedBuilder(
              animation: breath,
              builder: (context, child) {
                final lift = 2 + 2 * breath.value; // the hard shadow breathes
                return AnimatedScale(
                  scale: active ? 1.06 : 1,
                  duration: AppDurations.base,
                  curve: AppCurves.playful,
                  child: Container(
                    width: 58,
                    height: 58,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: AppColors.pink, // the stylist on the reference's hot pink
                      border: Border.all(color: AppColors.ink, width: AppBorders.width),
                      boxShadow: [BoxShadow(color: AppColors.ink, offset: Offset(lift, lift))],
                    ),
                    child: child,
                  ),
                );
              },
              // Zeno, the AI stylist, is the tab's icon
              child: const Padding(padding: EdgeInsets.all(3), child: ZaynAvatar(size: 46)),
            ),
          ),
        ),
      ),
    );
  }
}
