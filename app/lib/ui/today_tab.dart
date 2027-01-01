import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'capture.dart';
import 'help_page.dart';
import 'profile_page.dart';
import 'review_page.dart';
import 'theme.dart';
import 'tutor_card.dart';
import 'widgets.dart';
import 'word_page.dart';

/// Greeting, the words to review, today's goal and the newest words.
class TodayTab extends StatelessWidget {
  const TodayTab({super.key, required this.onShowWords});

  final VoidCallback onShowWords;

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final profile = state.profile!;
    final progress = state.progress!;
    final goalDone = progress.practisedToday >= profile.dailyGoal;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            const Seal(),
            const SizedBox(width: 10),
            const Expanded(
              child: Text(
                'HanziDay',
                style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800),
              ),
            ),
            const Icon(
              Icons.local_fire_department_outlined,
              color: HanziColors.amber,
            ),
            Text(progress.streak == 1 ? '1 day' : '${progress.streak} days'),
            const SizedBox(width: 4),
            IconButton(
              onPressed: () => openPage(context, const HelpPage()),
              tooltip: 'Help',
              icon: const Icon(Icons.help_outline),
            ),
            IconButton(
              onPressed: () => openPage(context, const ProfilePage()),
              tooltip: 'Profile',
              icon: Text(profile.emoji, style: const TextStyle(fontSize: 26)),
            ),
          ],
        ),
        const SizedBox(height: 14),
        Text(
          'Hello, ${profile.displayName}!',
          style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800),
        ),
        const Text(
          'Make a little Chinese part of your day.',
          style: TextStyle(color: HanziColors.muted),
        ),
        if (state.error case final error?)
          FeedbackBox(status: 'warn', title: 'Not up to date.', text: error),
        const SizedBox(height: 16),
        _ReviewCard(due: progress.due),
        const SizedBox(height: 12),
        PaperCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                goalDone
                    ? 'Today’s goal is done!'
                    : 'Today’s goal: ${progress.practisedToday} of '
                          '${profile.dailyGoal} words practised',
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 10),
              LinearProgressIndicator(
                value: (progress.practisedToday / profile.dailyGoal).clamp(
                  0,
                  1,
                ),
                minHeight: 7,
                borderRadius: BorderRadius.circular(8),
                color: HanziColors.jade,
                backgroundColor: HanziColors.line,
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        const TutorCard(),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: () => captureWord(context),
          icon: const Icon(Icons.photo_camera_outlined),
          label: const Text('Capture a new word'),
        ),
        if (state.words.isNotEmpty) ...[
          const SizedBox(height: 12),
          Row(
            children: [
              const Expanded(
                child: Text(
                  'Newest words',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
              ),
              TextButton(onPressed: onShowWords, child: const Text('View all')),
            ],
          ),
          Row(
            children: [
              for (final word in state.words.take(3))
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 3),
                    child: PaperCard(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 6,
                        vertical: 10,
                      ),
                      onTap: () => openPage(context, WordPage(word: word)),
                      child: Column(
                        children: [
                          Text(
                            word.pinyin,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(color: HanziColors.muted),
                          ),
                          FittedBox(child: Han(word.han)),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ],
      ],
    );
  }
}

class _ReviewCard extends StatelessWidget {
  const _ReviewCard({required this.due});

  final int due;

  @override
  Widget build(BuildContext context) => PaperCard(
    color: due > 0 ? HanziColors.action : HanziColors.jade,
    padding: const EdgeInsets.all(18),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Overline('Spaced review', color: Colors.white),
              const SizedBox(height: 8),
              Text(
                switch (due) {
                  0 => 'All words reviewed',
                  1 => '1 word to review',
                  _ => '$due words to review',
                },
                style: const TextStyle(
                  fontSize: 24,
                  fontWeight: FontWeight.w700,
                  color: Colors.white,
                ),
              ),
              if (due > 0) ...[
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: () => openPage(context, const ReviewPage()),
                  style: FilledButton.styleFrom(
                    backgroundColor: HanziColors.paper,
                    foregroundColor: HanziColors.action,
                  ),
                  child: const Text('Start'),
                ),
              ],
            ],
          ),
        ),
        const ExcludeSemantics(
          child: Han('习', size: 60, color: Colors.white38),
        ),
      ],
    ),
  );
}
