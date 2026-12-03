import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:smartfit/features/chatbot/mascot/stylist_character.dart';
import 'package:smartfit/features/chatbot/mascot/zayn_mood.dart';
import 'package:smartfit/features/chatbot/mascot/zayn_hero.dart';
import 'package:smartfit/features/chatbot/screens/ai_stylist_chat_screen.dart';
import 'package:smartfit/features/chatbot/widgets/guided_style_flow.dart';
import 'package:smartfit/shared_widgets/sf_scaffold.dart';
import 'package:smartfit/shared_widgets/stylist/stylist_choice.dart';

import '../helpers/screenshot_harness.dart';

/// Visual review of the AI stylist chat in the neo-brutalist design (30 Nov 2026, the user's reference
/// picture): the stylist on the pink panel with the lime name tag, the greeting, the occasion cards,
/// and the occasion memory (saved note, "change it?", the chip). Skipped unless SF_SCREENSHOT_DIR is set.
/// Built from the chat's own widgets (the whole screen needs the live chat services).
void main() {
  Widget chat({required bool memory}) => SFScaffold(
        body: ListView(
          padding: const EdgeInsets.only(bottom: 40),
          children: [
            ZaynHero(compact: memory),
            if (memory)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 10, 20, 6),
                child: OccasionChip(label: 'Party / Event', onTap: () {}),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 0),
              child: memory
                  ? Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const OccasionNote(label: 'Party / Event'),
                        OccasionChangeCard(
                          from: 'Party / Event',
                          to: 'Wedding / Mehndi',
                          active: true,
                          onAnswer: (_) {},
                        ),
                      ],
                    )
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        StylistGreetingCard(
                          name: StylistChoice.current.value.displayName,
                          body: "Let's find your perfect outfit together. First, tell me...",
                        ),
                        const SizedBox(height: 14),
                        GuidedStyleFlow(onDone: (_) {}),
                      ],
                    ),
            ),
          ],
        ),
      );

  for (final mode in [ThemeMode.light, ThemeMode.dark]) {
    for (final stylist in [StylistSetting.zayn, StylistSetting.aiza]) {
      testWidgets('chat: ${stylist.name} new chat and occasion memory (${mode.name})', (tester) async {
        SharedPreferences.setMockInitialValues({});
        await StylistChoice.choose(stylist);
        addTearDown(StylistChoice.reset);
        final who = stylist == StylistSetting.aiza ? 'aiza' : 'zeno';

        await pumpScreen(tester, chat(memory: false), mode: mode);
        // the stylist pictures, decoded before the shots (the first frame would show the empty panel)
        final element = tester.element(find.byType(ZaynHero));
        await tester.runAsync(() async {
          for (final s in Stylist.values) {
            for (final m in ZaynMood.values) {
              await precacheImage(AssetImage(poseFor(s, m).asset), element);
            }
          }
          await precacheImage(const AssetImage('assets/mascot/v3/avatar_zeno.webp'), element);
          await precacheImage(const AssetImage('assets/mascot/v3/avatar_aiza.webp'), element);
        });
        await pumpFrames(tester, const Duration(milliseconds: 1500));
        await saveScreenshot(tester, 'chat_${who}_new_${mode.name}');

        await pumpScreen(tester, chat(memory: true), mode: mode);
        await pumpFrames(tester, const Duration(milliseconds: 1500));
        await saveScreenshot(tester, 'chat_${who}_occasion_${mode.name}');
      }, skip: !screenshotsEnabled);
    }
  }
}
