import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/errors/failure.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/tryon/data/tryon_api_service.dart';
import 'package:smartfit/features/tryon/providers/spin3d_provider.dart';
import 'package:smartfit/features/tryon/screens/tryon_screen.dart';

import '../../helpers/fake_dio_adapter.dart';

/// The 3D turn of a finished try-on (2 Dec 2026): one try-on picture in, 36 views out, shown as a
/// drag-to-turn model. No four photos.
void main() {
  List<String> frames(int n) => [for (var i = 0; i < n; i++) 'http://img.test/$i.jpg'];

  test('start, then polls until the 36 views arrive', () async {
    var polls = 0;
    final adapter = FakeDioAdapter((o) {
      expect(o.path, endsWith('/tryon/job1/spin3d'));
      if (o.method == 'POST') return {'status': 'running', 'estimated_seconds': 180, 'mode': 'modal'};
      polls++;
      return polls < 2
          ? {'status': 'running', 'elapsed_seconds': 30}
          : {'status': 'done', 'frame_urls': frames(36), 'mode': 'modal'};
    });
    final c = Spin3DController(TryOnApiService(fakeDio(adapter)), pollEvery: const Duration(milliseconds: 10));
    addTearDown(c.dispose);

    await c.start('job1');
    expect(c.state.running, isTrue);
    expect(c.state.job!.estimatedSeconds, 180);

    for (var i = 0; i < 50 && !(c.state.job?.isDone ?? false); i++) {
      await Future<void>.delayed(const Duration(milliseconds: 10));
    }
    expect(c.state.job!.isDone, isTrue);
    expect(c.state.job!.frameUrls, hasLength(36));
    expect(c.state.running, isFalse);
    expect(polls, 2, reason: 'polling stops once the views are in');
  });

  test('a refused start (3D unavailable) is shown as a failure, not a spinner', () async {
    final adapter = FakeDioAdapter((_) => {
          'error': {'code': 'SPIN3D_UNAVAILABLE', 'message': 'The 3D view is not available right now.'},
        })
      ..status = 503;
    final c = Spin3DController(TryOnApiService(fakeDio(adapter)));
    addTearDown(c.dispose);

    await c.start('job1');
    expect(c.state.running, isFalse);
    expect(c.state.failure, isA<Failure>());
  });

  test('another try-on starts from nothing', () async {
    final adapter = FakeDioAdapter((_) => {'status': 'done', 'frame_urls': frames(36)});
    final c = Spin3DController(TryOnApiService(fakeDio(adapter)));
    addTearDown(c.dispose);

    await c.start('job1');
    expect(c.state.job!.isDone, isTrue);
    c.follow('job2');
    expect(c.state.jobId, 'job2');
    expect(c.state.job, isNull);
  });

  testWidgets('the section offers "See it in 3D", then shows the building card', (tester) async {
    final adapter = FakeDioAdapter((_) => {'status': 'running', 'estimated_seconds': 180});
    await tester.pumpWidget(ProviderScope(
      overrides: [
        spin3dControllerProvider.overrideWith(
          (ref) => Spin3DController(TryOnApiService(fakeDio(adapter)), pollEvery: const Duration(hours: 1)),
        ),
      ],
      child: MaterialApp(
        theme: AppTheme.lightTheme,
        home: const MediaQuery(
          data: MediaQueryData(disableAnimations: true),
          child: Scaffold(body: SingleChildScrollView(child: Spin3DSection(jobId: 'job1'))),
        ),
      ),
    ));
    await tester.pump();

    expect(find.text('See it in 3D'), findsOneWidget);
    await tester.tap(find.text('See it in 3D'));
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 10)); // lets the fake request answer
    }

    expect(find.text('Building your 3D model'), findsOneWidget);
    expect(find.textContaining('About 3 minutes'), findsOneWidget);
    await tester.pumpWidget(const SizedBox()); // disposes the controller and its timer
  });
}
