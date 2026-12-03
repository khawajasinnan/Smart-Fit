import 'dart:io';
import 'dart:math';

import 'package:fake_async/fake_async.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartfit/core/theme/app_theme.dart';
import 'package:smartfit/features/chatbot/data/services/chatbot_api_service.dart';
import 'package:smartfit/features/chatbot/mascot/zayn_hero.dart';
import 'package:smartfit/features/chatbot/mascot/zayn_mood.dart';
import 'package:smartfit/features/chatbot/mascot/stylist_character.dart';
import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';
import 'package:smartfit/shared_widgets/zayn_avatar.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Zeno, the AI stylist mascot (spec §23.14).
void main() {
  group('ZaynController', () {
    test('a reaction shows its mood and a line, then relaxes to idle', () {
      fakeAsync((async) {
        final zayn = ZaynController(random: Random(1));
        zayn.react(ZaynMood.excited);
        expect(zayn.state.mood, ZaynMood.excited);
        expect(zaynQuips[ZaynMood.excited], contains(zayn.state.quip));
        async.elapse(ZaynController.defaultHold + const Duration(milliseconds: 1));
        expect(zayn.state.mood, ZaynMood.idle);
        expect(zayn.state.quip, isNull);
        zayn.dispose();
      });
    });

    test('thinking holds until the next event', () {
      fakeAsync((async) {
        final zayn = ZaynController(random: Random(1));
        zayn.react(ZaynMood.thinking, hold: null);
        async.elapse(const Duration(minutes: 5));
        expect(zayn.state.mood, ZaynMood.thinking);
        zayn.react(ZaynMood.happy);
        expect(zayn.state.mood, ZaynMood.happy);
        zayn.dispose();
      });
    });

    test('typing keeps listening without repeating the line on every key', () {
      fakeAsync((async) {
        final zayn = ZaynController(random: Random(1));
        zayn.listening();
        final first = zayn.state.quip;
        expect(zayn.state.mood, ZaynMood.listening);
        zayn.listening();
        zayn.listening();
        expect(zayn.state.quip, first);
        async.elapse(const Duration(seconds: 5));
        expect(zayn.state.mood, ZaynMood.idle);
        zayn.dispose();
      });
    });

    test('typing does not interrupt a reaction to the last reply', () {
      final zayn = ZaynController(random: Random(1));
      zayn.react(ZaynMood.sad);
      zayn.listening();
      expect(zayn.state.mood, ZaynMood.sad);
      zayn.dispose();
    });

    test('a poke gets a playful reaction and a poke line', () {
      final zayn = ZaynController(random: Random(3));
      zayn.poke();
      expect([ZaynMood.sassy, ZaynMood.wink, ZaynMood.hairflip, ZaynMood.cool, ZaynMood.dance, ZaynMood.eyeroll,
              ZaynMood.vogue, ZaynMood.snap, ZaynMood.kiss, ZaynMood.spin, ZaynMood.strut, ZaynMood.selfie],
          contains(zayn.state.mood));
      expect(zaynPokeQuips, contains(zayn.state.quip));
      zayn.dispose();
    });
  });

  test('every mood has lines for both stylists (except idle) and a picture that exists', () {
    for (final mood in ZaynMood.values) {
      if (mood != ZaynMood.idle) {
        expect(zaynQuips[mood], isNotEmpty, reason: mood.name);
        expect(aizaQuips[mood], isNotEmpty, reason: 'aiza ${mood.name}');
      }
      for (final s in Stylist.values) {
        expect(File(poseFor(s, mood).asset).existsSync(), isTrue, reason: '${s.name} ${mood.name}');
      }
    }
    // Aiza speaks with female verb forms, Zeno with male ones
    final aiza = aizaQuips.values.expand((l) => l).join(' ');
    expect(aiza, isNot(contains('raha hoon')));
    expect(aiza, contains('rahi hoon'));
    for (final s in Stylist.values) {
      expect(File(ZaynAvatar.assets[s]!).existsSync(), isTrue);
    }
    expect(File('assets/mascot/eyes.html').existsSync() && File('assets/mascot/still/eyes.png').existsSync(), isTrue);
  });

  test('both stylists change pose with the mood (30 Nov 2026: 8 approved poses each)', () {
    for (final (who, stylist) in [('zeno', Stylist.zayn), ('aiza', Stylist.aiza)]) {
      expect(poseFor(stylist, ZaynMood.idle).asset, 'assets/mascot/v3/${who}_present.webp');
      expect(poseFor(stylist, ZaynMood.hello).asset, endsWith('${who}_wave.webp'));
      expect(poseFor(stylist, ZaynMood.thinking).asset, endsWith('${who}_think.webp'));
      expect(poseFor(stylist, ZaynMood.listening).asset, endsWith('${who}_listen.webp'));
      expect(poseFor(stylist, ZaynMood.excited).asset, endsWith('${who}_excited.webp'));
      expect(poseFor(stylist, ZaynMood.thumbsup).asset, endsWith('${who}_wink.webp'));
      expect(poseFor(stylist, ZaynMood.love).asset, endsWith('${who}_love.webp'));
      expect(poseFor(stylist, ZaynMood.confused).asset, endsWith('${who}_confused.webp'));
    }
    expect(poseFor(Stylist.aiza, ZaynMood.thinking).sign, PoseSign.question);
    expect(poseFor(Stylist.zayn, ZaynMood.love).sign, PoseSign.heart);
    expect(poseFor(Stylist.zayn, ZaynMood.confused).sign, PoseSign.none); // no swirls since 1 Dec 2026
  });

  test('every pose picture exists in the app', () {
    for (final stylist in Stylist.values) {
      for (final mood in ZaynMood.values) {
        final asset = poseFor(stylist, mood).asset;
        expect(File(asset).existsSync(), isTrue, reason: asset);
      }
    }
  });

  test('Aiza for women, Zeno otherwise, unless the user picks one', () {
    expect(StylistChoice.resolve(StylistSetting.auto, 'female'), Stylist.aiza);
    expect(StylistChoice.resolve(StylistSetting.auto, 'Woman'), Stylist.aiza);
    expect(StylistChoice.resolve(StylistSetting.auto, 'male'), Stylist.zayn);
    expect(StylistChoice.resolve(StylistSetting.auto, null), Stylist.zayn);
    expect(StylistChoice.resolve(StylistSetting.zayn, 'female'), Stylist.zayn);
    expect(StylistChoice.resolve(StylistSetting.aiza, 'male'), Stylist.aiza);
  });

  test('the stylist backend knows every mood the reply can carry', () {
    // backend/services/chat_orchestrator/tools.py MOODS = moods the AI may tag
    final tools = File('../backend/services/chat_orchestrator/tools.py').readAsStringSync();
    final backend = RegExp(r'MOODS = \(([^)]*)\)').firstMatch(tools)!.group(1)!;
    final names = RegExp(r'"(\w+)"').allMatches(backend).map((m) => m.group(1)).toSet();
    // idle / hello / listening come from app events, not the AI
    final expected = ZaynMood.values.map((m) => m.name).toSet()..removeAll(['idle', 'hello', 'listening']);
    expect(names, expected);
  });

  test('moods from the stylist reply', () {
    expect(ZaynMood.fromName('Sassy'), ZaynMood.sassy);
    expect(ZaynMood.fromName('furious'), isNull);
    expect(ZaynMood.fromName(null), isNull);
    final reply = ChatbotReply.fromJson(const {'reply': 'Kamaal!', 'mood': 'love'});
    expect(reply.mood, 'love');
    expect(reply.isError, isFalse);
  });

  group('ZaynHero', () {
    Future<ProviderContainer> pump(WidgetTester tester, {required bool compact}) async {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      await tester.pumpWidget(UncontrolledProviderScope(
        container: container,
        child: MaterialApp(
          theme: AppTheme.lightTheme,
          home: MediaQuery(
            data: const MediaQueryData(size: Size(412, 915), disableAnimations: true),
            child: Scaffold(body: Column(children: [ZaynHero(compact: compact)])),
          ),
        ),
      ));
      return container;
    }

    testWidgets('large on a new chat, compact later; the stylist character in it', (tester) async {
      StylistChoice.reset();
      await pump(tester, compact: false);
      await tester.pumpAndSettle();
      expect(tester.getSize(find.byType(ZaynHero)).height, ZaynHero.expandedHeight);
      expect(find.byType(StylistCharacter), findsOneWidget);
      expect(find.byType(Image), findsOneWidget);

      await pump(tester, compact: true);
      await tester.pumpAndSettle();
      expect(tester.getSize(find.byType(ZaynHero)).height, ZaynHero.compactHeight);
    });

    testWidgets('shows what Zeno says and reacts to a tap', (tester) async {
      final container = await pump(tester, compact: true);
      container.read(zaynProvider.notifier).react(ZaynMood.sassy, quip: 'Darling, trust me on this one.');
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.text('Darling, trust me on this one.'), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp('Zeno, your AI stylist, is sassy')), findsOneWidget);

      SharedPreferences.setMockInitialValues({});
      await StylistChoice.choose(StylistSetting.aiza); // Settings -> AI stylist
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.bySemanticsLabel(RegExp('Aiza, your AI stylist, is sassy')), findsOneWidget);
      final shown = tester.widget<Image>(find.byType(Image)).image as AssetImage;
      expect(shown.assetName, endsWith('aiza_wink.webp'));
      StylistChoice.reset();

      await tester.tap(find.byType(ZaynHero));
      await tester.pump(const Duration(milliseconds: 400));
      expect([...zaynPokeQuips, ...aizaPokeQuips], contains(container.read(zaynProvider).quip));
      await tester.pumpAndSettle(const Duration(seconds: 5));
    });
  });
}
