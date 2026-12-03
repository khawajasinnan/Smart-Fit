import 'package:shared_preferences/shared_preferences.dart';

/// What "Trending for you" showed this user recently, on this phone (24 Nov 2026: it showed the same
/// products every time). Sent with the next request so new products come first, plus a rotation
/// number that changes on every refresh. Only product ids, never anything personal.
class TrendingHistory {
  TrendingHistory(this._prefs);

  final SharedPreferences _prefs;

  /// How many recently shown products are remembered (about 6 refreshes of 10).
  static const int keep = 60;

  static String _seenKey(String userId) => 'trending_seen_$userId';
  static String _rotationKey(String userId) => 'trending_rotation_$userId';

  List<String> seen(String userId) => _prefs.getStringList(_seenKey(userId)) ?? const [];

  /// The next rotation number (a new one for every refresh). A new user starts at their own number
  /// (29 Nov 2026), so two new users with similar profiles don't see the same first picks.
  Future<int> nextRotation(String userId) async {
    final next = (_prefs.getInt(_rotationKey(userId)) ?? startFor(userId)) + 1;
    await _prefs.setInt(_rotationKey(userId), next);
    return next;
  }

  /// Remember what was just shown; the oldest are forgotten beyond [keep].
  Future<void> remember(String userId, List<String> ids) async {
    final all = [...seen(userId).where((id) => !ids.contains(id)), ...ids];
    await _prefs.setStringList(_seenKey(userId), all.length > keep ? all.sublist(all.length - keep) : all);
  }

  /// A stable number from the user id (FNV-1a), the same on every phone and every run.
  static int startFor(String userId) {
    var h = 0x811c9dc5;
    for (final c in userId.codeUnits) {
      h = ((h ^ c) * 0x01000193) & 0xffffffff;
    }
    return h % 1000000;
  }
}
