import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/features/chatbot/data/models/chat_message_model.dart';
import 'package:smartfit/features/chatbot/providers/chat_provider.dart';
import 'package:smartfit/features/home/data/trending_history.dart';
import 'package:smartfit/features/recommendation/data/models/product_recommendation_model.dart';

/// 24 Nov 2026: "Trending for you" showed the same products every time, and asking Zeno for crop tops
/// twice showed the same ones. What was shown is remembered and sent with the next request.
void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('trending remembers what it showed, per user, newest last, up to its limit', () async {
    final h = TrendingHistory(await SharedPreferences.getInstance());
    expect(h.seen('u1'), isEmpty);
    await h.remember('u1', ['a', 'b']);
    await h.remember('u1', ['b', 'c']);
    expect(h.seen('u1'), ['a', 'b', 'c']); // "b" once, moved to the newest
    expect(h.seen('u2'), isEmpty); // another user on the same phone
    await h.remember('u1', [for (var i = 0; i < 100; i++) 'p$i']);
    expect(h.seen('u1').length, TrendingHistory.keep);
    expect(h.seen('u1').last, 'p99');
  });

  test('every refresh is a new rotation', () async {
    final h = TrendingHistory(await SharedPreferences.getInstance());
    final first = await h.nextRotation('u1');
    expect(await h.nextRotation('u1'), first + 1);
    // two new users start from different numbers, so their first "Trending" picks differ
    expect(TrendingHistory.startFor('user-a'), isNot(TrendingHistory.startFor('user-b')));
    expect(TrendingHistory.startFor('user-a'), TrendingHistory.startFor('user-a'));
  });

  test('the chat sends every product it has shown, once each', () {
    ProductRecommendation p(String id) => ProductRecommendation.fromJson({
      'id': id, 'brand': 'B', 'title': 'Crop Top', 'product_url': 'https://shop.example/products/$id',
    });
    var n = 0;
    ChatMessageModel m(String role, String content, [List<ProductRecommendation> products = const []]) =>
        ChatMessageModel(id: '${n++}', sessionId: 's', role: role, content: content, createdAt: DateTime(2026),
            products: products);
    final messages = [
      m('user', 'crop tops'),
      m('assistant', 'Here you go', [p('a'), p('b')]),
      m('user', 'more'),
      m('assistant', 'More', [p('b'), p('c')]),
    ];
    expect(shownInChat(messages), ['a', 'b', 'c']);
  });
}
