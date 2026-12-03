import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:smartfit/core/notifications/notification_service.dart';
import 'package:smartfit/core/providers/notification_provider.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/shared_widgets/sf_loader.dart';
import 'package:smartfit/core/router/app_router.dart';
import 'package:smartfit/core/providers/theme_provider.dart';
import 'package:smartfit/features/chatbot/notifications/zayn_notifications.dart';
import 'package:smartfit/core/constants/app_colors.dart';
import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';

/// Root application widget
class SmartFitApp extends ConsumerWidget {
  const SmartFitApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final themeMode = ref.watch(themeProvider);
    final router = ref.watch(appRouterProvider);
    // Start notifications with the app so the daily reminder is (re)scheduled.
    ref.watch(notificationNotifierProvider.select((s) => s.isEnabled));
    // Zeno's 3-a-day notifications (funny, roast, chill): planned a week ahead, re-planned on changes.
    final zayn = ref.watch(zaynNotificationsProvider);
    // A tapped notification opens its screen (the router's guards still apply);
    // Zeno's answer buttons are saved as feedback first.
    NotificationService.instance
      ..onTapRoute = router.go
      ..onAction = (payload, actionId) => zayn.handle(payload, actionId, router.go);

    // 2 Dec 2026, the user: pink buttons for women, purple for men, by the profile's gender (even when
    // the user picked the other stylist in Settings); unknown gender: the stylist's colour.
    return ValueListenableBuilder<bool>(
      valueListenable: StylistChoice.menAccent,
      builder: (context, men, _) {
        AppColors.useAccentFor(men: men);
        return _app(themeMode, router);
      },
    );
  }

  Widget _app(ThemeMode themeMode, GoRouter router) {
    return MaterialApp.router(
      title: 'SmartFit',
      debugShowCheckedModeBanner: false,
      themeMode: themeMode,
      theme: AppTheme.lightTheme,
      darkTheme: AppTheme.darkTheme,
      routerConfig: router,
      // Decode the loader's 3D kurta frames while the splash shows, so the
      // first page loader never spins an empty ring.
      builder: (context, child) {
        ClothFrames.precache(context);
        return child ?? const SizedBox.shrink();
      },
    );
  }
}
