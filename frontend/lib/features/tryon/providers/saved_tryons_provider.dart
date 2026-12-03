import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:smartfit/core/providers/supabase_provider.dart';
import 'package:smartfit/features/tryon/data/tryon_api_service.dart';
import 'package:smartfit/features/tryon/data/tryon_models.dart';

/// The user's saved try-ons (29 Nov 2026), kept in their account on the server so they show on any
/// phone. Loaded when first watched; saving or removing updates the list straight away.
class SavedTryOnsNotifier extends StateNotifier<AsyncValue<List<SavedTryOn>>> {
  SavedTryOnsNotifier(this._api) : super(const AsyncValue.loading()) {
    load();
  }

  final TryOnApiService _api;

  Future<void> load() async {
    state = const AsyncLoading<List<SavedTryOn>>().copyWithPrevious(state);
    try {
      final items = await _api.listSaved();
      if (mounted) state = AsyncValue.data(items);
    } catch (e, st) {
      if (mounted) state = AsyncValue<List<SavedTryOn>>.error(e, st).copyWithPrevious(state);
    }
  }

  /// Saves a finished try-on; returns it, or throws (the screen tells the user).
  Future<SavedTryOn> save({
    required String title,
    required Map<String, String> paths,
    String? jobId,
    Map<String, dynamic>? product,
  }) async {
    final saved = await _api.saveTryOn(title: title, paths: paths, jobId: jobId, product: product);
    final rest = (state.valueOrNull ?? const <SavedTryOn>[]).where((s) => s.id != saved.id);
    if (mounted) state = AsyncValue.data([saved, ...rest]);
    return saved;
  }

  Future<void> remove(String id) async {
    final before = state.valueOrNull ?? const <SavedTryOn>[];
    state = AsyncValue.data([for (final s in before) if (s.id != id) s]); // at once; restored on failure
    try {
      await _api.deleteSaved(id);
    } catch (_) {
      if (mounted) state = AsyncValue.data(before);
      rethrow;
    }
  }

  /// Whether these result images are already saved.
  bool isSaved(Map<String, String> paths) {
    final items = state.valueOrNull ?? const <SavedTryOn>[];
    return items.any((s) => _same(s.paths, paths));
  }

  static bool _same(Map<String, String> a, Map<String, String> b) =>
      a.length == b.length && a.entries.every((e) => b[e.key] == e.value);
}

final savedTryOnsProvider = StateNotifierProvider<SavedTryOnsNotifier, AsyncValue<List<SavedTryOn>>>((ref) {
  // a different user on the same phone gets their own list (the list is rebuilt when the user changes)
  ref.watch(currentUserProvider.select((u) => u?.id));
  return SavedTryOnsNotifier(ref.watch(tryOnApiServiceProvider));
});
