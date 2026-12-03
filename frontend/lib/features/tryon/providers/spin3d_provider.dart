import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:smartfit/core/errors/failure.dart';
import 'package:smartfit/features/tryon/data/tryon_api_service.dart';
import 'package:smartfit/features/tryon/data/tryon_models.dart';

/// The 3D turn of one finished try-on (2 Dec 2026, the user: "a model of me in the clothes that rotates,
/// not four photos"). Separate from the try-on flow: it starts only when asked, polls every few seconds
/// and belongs to one try-on job.
@immutable
class Spin3DState {
  const Spin3DState({this.jobId, this.job, this.starting = false, this.failure});

  final String? jobId;
  final Spin3DJob? job;
  final bool starting;
  final Failure? failure;

  bool get running => starting || (job?.isRunning ?? false);
}

class Spin3DController extends StateNotifier<Spin3DState> {
  Spin3DController(this._api, {this.pollEvery = const Duration(seconds: 5)}) : super(const Spin3DState());

  final TryOnApiService _api;
  final Duration pollEvery;
  Timer? _timer;
  bool _polling = false;
  int _errors = 0;

  /// What this controller shows belongs to [jobId]; another try-on starts from nothing.
  void follow(String jobId) {
    if (state.jobId == jobId) return;
    _stop();
    state = Spin3DState(jobId: jobId);
  }

  Future<void> start(String jobId) async {
    follow(jobId);
    state = Spin3DState(jobId: jobId, starting: true);
    try {
      final job = await _api.start3d(jobId);
      if (!mounted || state.jobId != jobId) return;
      state = Spin3DState(jobId: jobId, job: job);
      if (job.isRunning) _startPolling(jobId);
    } on Failure catch (f) {
      if (mounted && state.jobId == jobId) state = Spin3DState(jobId: jobId, failure: f);
    }
  }

  void _startPolling(String jobId) {
    _stop();
    _errors = 0;
    _timer = Timer.periodic(pollEvery, (_) => _pollOnce(jobId));
  }

  Future<void> _pollOnce(String jobId) async {
    if (_polling) return;
    _polling = true;
    try {
      final job = await _api.poll3d(jobId);
      _errors = 0;
      if (!mounted || state.jobId != jobId) return;
      state = Spin3DState(jobId: jobId, job: job);
      if (!job.isRunning) _stop();
    } on Failure catch (f) {
      _errors++;
      if (mounted && state.jobId == jobId && (f.statusCode == 404 || _errors >= 4)) {
        _stop();
        state = Spin3DState(jobId: jobId, failure: f);
      }
    } finally {
      _polling = false;
    }
  }

  void _stop() {
    _timer?.cancel();
    _timer = null;
  }

  @override
  void dispose() {
    _stop();
    super.dispose();
  }
}

final spin3dControllerProvider = StateNotifierProvider<Spin3DController, Spin3DState>(
  (ref) => Spin3DController(ref.watch(tryOnApiServiceProvider)),
);
