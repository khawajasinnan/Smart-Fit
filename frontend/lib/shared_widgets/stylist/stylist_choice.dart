import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// The two stylist characters (25 Nov 2026, the user's UI images): Zeno, the genie boy in the purple
/// hoodie, and Aiza, the girl in the purple hoodie. By default a woman sees Aiza and everyone else
/// Zeno; the user can pick one in Settings → AI stylist.
enum Stylist {
  zayn('Zeno', 'he'),
  aiza('Aiza', 'she');

  const Stylist(this.displayName, this.pronoun);

  final String displayName;
  final String pronoun;

  /// What the chat service is told (ChatRequest.stylist).
  String get apiName => name;
}

enum StylistSetting { auto, zayn, aiza }

/// The character on screen, for widgets anywhere (the avatar, the chat hero, the landing page).
/// Not a Riverpod provider on purpose: the avatar is used in places without a ProviderScope.
abstract final class StylistChoice {
  static const prefsKey = 'stylist_choice';

  /// The character shown now; widgets listen to it.
  static final ValueNotifier<Stylist> current = ValueNotifier(Stylist.zayn);

  /// The app's accent: purple for men, pink for women (2 Dec 2026, the user). From the profile's gender;
  /// before it is known (or "prefer not to say"), from the stylist on screen.
  static final ValueNotifier<bool> menAccent = ValueNotifier(true);

  static StylistSetting _setting = StylistSetting.auto;
  static String? _gender;

  static StylistSetting get setting => _setting;

  /// Auto: Aiza for a woman, Zeno otherwise; or the user's own pick.
  static Stylist resolve(StylistSetting setting, String? gender) => switch (setting) {
        StylistSetting.zayn => Stylist.zayn,
        StylistSetting.aiza => Stylist.aiza,
        StylistSetting.auto => _isWoman(gender) ? Stylist.aiza : Stylist.zayn,
      };

  static bool _isWoman(String? gender) {
    final g = (gender ?? '').trim().toLowerCase();
    return g == 'female' || g == 'woman' || g == 'women' || g == 'f';
  }

  /// Reads the saved pick (main(), before the first frame). Never throws.
  static Future<void> load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getString(prefsKey);
      _setting = StylistSetting.values.firstWhere((s) => s.name == saved, orElse: () => StylistSetting.auto);
    } catch (_) {
      _setting = StylistSetting.auto;
    }
    _apply();
  }

  /// The signed-in user's gender from their profile (the router's guard reports it).
  static void setGender(String? gender) {
    if (gender == _gender) return;
    _gender = gender;
    scheduleMicrotask(_apply); // reported while the router builds: listeners update after it
  }

  /// Settings → AI stylist.
  static Future<void> choose(StylistSetting setting) async {
    _setting = setting;
    _apply();
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(prefsKey, setting.name);
    } catch (_) {
      // not saved: still applies until the app closes
    }
  }

  static void _apply() {
    current.value = resolve(_setting, _gender);
    menAccent.value = accentForMen(_gender, current.value);
  }

  /// Purple (men) or pink (women): the profile's gender decides; otherwise the stylist shown.
  static bool accentForMen(String? gender, Stylist stylist) {
    final g = (gender ?? '').trim().toLowerCase();
    if (_isWoman(g)) return false;
    if (g == 'male' || g == 'man' || g == 'men' || g == 'm') return true;
    return stylist == Stylist.zayn;
  }

  @visibleForTesting
  static void reset() {
    _setting = StylistSetting.auto;
    _gender = null;
    current.value = Stylist.zayn;
    menAccent.value = true;
  }
}
