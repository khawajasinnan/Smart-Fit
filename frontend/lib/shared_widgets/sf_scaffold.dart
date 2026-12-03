import 'package:flutter/material.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/core/theme/sf_colors.dart';

/// The standard SmartFit page: the cream (or charcoal) page with grid paper behind the content.
class SFScaffold extends StatelessWidget {
  const SFScaffold({
    super.key,
    required this.body,
    this.appBar,
    this.floatingActionButton,
    this.bottomNavigationBar,
    this.showOrbs = true,
    this.orbIntensity = 1,
    this.safeArea = true,
    this.extendBodyBehindAppBar = false,
    this.resizeToAvoidBottomInset = true,
    this.backgroundColor,
  });

  final Widget body;
  final PreferredSizeWidget? appBar;
  final Widget? floatingActionButton;
  final Widget? bottomNavigationBar;
  final bool showOrbs;
  final double orbIntensity;

  /// Wrap the body in a SafeArea (off for full-bleed hero layouts).
  final bool safeArea;
  final bool extendBodyBehindAppBar;
  final bool resizeToAvoidBottomInset;
  final Color? backgroundColor;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: backgroundColor ?? Theme.of(context).scaffoldBackgroundColor,
      appBar: appBar,
      extendBodyBehindAppBar: extendBodyBehindAppBar,
      resizeToAvoidBottomInset: resizeToAvoidBottomInset,
      floatingActionButton: floatingActionButton,
      bottomNavigationBar: bottomNavigationBar,
      body: Stack(
        fit: StackFit.expand,
        children: [
          // the lavender wash of the user's UI images (25 Nov 2026); a page's own colour wins
          if (backgroundColor == null)
            Positioned.fill(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: context.isDark ? AppColors.pageGradientDark : AppColors.pageGradient,
                ),
              ),
            ),
          if (safeArea) SafeArea(bottom: false, child: body) else body,
        ],
      ),
    );
  }
}
