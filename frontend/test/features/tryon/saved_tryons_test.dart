import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/features/tryon/data/tryon_api_service.dart';
import 'package:smartfit/features/tryon/data/tryon_models.dart';
import 'package:smartfit/features/tryon/providers/saved_tryons_provider.dart';

/// Saved try-ons (29 Nov 2026): kept in the user's account, shown at the top of the Try-On screen.
class _FakeApi extends TryOnApiService {
  _FakeApi() : super(Dio());

  final List<SavedTryOn> server = [];
  bool failDelete = false;
  Map<String, dynamic>? sentProduct;
  String? sentJob;

  @override
  Future<List<SavedTryOn>> listSaved() async => List.of(server);

  @override
  Future<SavedTryOn> saveTryOn({
    required String title,
    required Map<String, String> paths,
    String? jobId,
    Map<String, dynamic>? product,
  }) async {
    sentProduct = product;
    sentJob = jobId;
    final same = server.where((s) => s.paths.toString() == paths.toString()).toList();
    final saved = SavedTryOn(
      id: same.isEmpty ? 'id${server.length}' : same.first.id,
      title: title,
      paths: paths,
      product: product,
      savedAt: DateTime(2026, 11, 29),
    );
    server
      ..removeWhere((s) => s.id == saved.id)
      ..insert(0, saved);
    return saved;
  }

  @override
  Future<void> deleteSaved(String id) async {
    if (failDelete) throw Exception('offline');
    server.removeWhere((s) => s.id == id);
  }
}

Future<void> _settle() => Future<void>.delayed(Duration.zero);

void main() {
  test('the server data is read into a saved try-on', () {
    final s = SavedTryOn.fromJson({
      'id': 'a1',
      'title': 'Lawn suit',
      'paths': {'front': 'u/f.jpg', 'back': 'u/b.jpg'},
      'garment_path': 'u/saved/a1_garment.jpg',
      'product': {'brand': 'Khaadi', 'title': 'Lawn suit'},
      'saved_at': '2026-11-29T10:00:00Z',
    });
    expect(s.coverPath, 'u/f.jpg');
    expect(s.isOwnClothes, isFalse);
    expect(s.paths.length, 2);
    final own = SavedTryOn.fromJson({'id': 'b', 'title': 'My top', 'paths': {'back': 'u/b.jpg'}});
    expect(own.isOwnClothes, isTrue);
    expect(own.coverPath, 'u/b.jpg'); // no front: the first side
  });

  test('loads, saves own clothes and store products, and knows what is saved', () async {
    final api = _FakeApi();
    final n = SavedTryOnsNotifier(api);
    await _settle();
    expect(n.state.value, isEmpty);

    await n.save(title: 'My top', paths: {'front': 'u/1.jpg'}, jobId: 'job-1');
    expect(api.sentJob, 'job-1'); // the clothes photo is kept for the card while the job exists
    expect(api.sentProduct, isNull);
    await n.save(title: 'Hoodie', paths: {'front': 'u/2.jpg'}, product: {'brand': 'Outfitters'});
    expect(n.state.value!.map((s) => s.title), ['Hoodie', 'My top']); // newest first
    expect(n.isSaved({'front': 'u/1.jpg'}), isTrue);
    expect(n.isSaved({'front': 'u/3.jpg'}), isFalse);

    await n.save(title: 'My red top', paths: {'front': 'u/1.jpg'}); // the same images: updated, not doubled
    expect(n.state.value!.length, 2);
    expect(n.state.value!.first.title, 'My red top');
  });

  test('remove is instant and comes back if the server refuses', () async {
    final api = _FakeApi();
    final n = SavedTryOnsNotifier(api);
    await _settle();
    final s = await n.save(title: 'My top', paths: {'front': 'u/1.jpg'});

    api.failDelete = true;
    await expectLater(n.remove(s.id), throwsException);
    expect(n.state.value!.length, 1); // restored

    api.failDelete = false;
    await n.remove(s.id);
    expect(n.state.value, isEmpty);
    expect(api.server, isEmpty);
  });
}
