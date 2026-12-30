import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/tutor.dart';
import '../state/app_state.dart';
import 'capture.dart';
import 'pronunciation_page.dart';
import 'review_page.dart';
import 'theme.dart';
import 'tutor_page.dart';
import 'widgets.dart';
import 'word_page.dart';
import 'writing_page.dart';

/// The tutor's plan on the Today tab. Every step opens its screen.
class TutorCard extends StatefulWidget {
  const TutorCard({super.key});

  @override
  State<TutorCard> createState() => _TutorCardState();
}

class _TutorCardState extends State<TutorCard> {
  @override
  void initState() {
    super.initState();
    final state = context.read<AppState>();
    if (state.plan == null) {
      // After this frame: loading tells the widgets to build again.
      WidgetsBinding.instance.addPostFrameCallback((_) => state.loadPlan());
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final plan = state.plan;
    return PaperCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(child: Overline('Your tutor')),
              if (state.planning)
                const Padding(
                  padding: EdgeInsets.all(14),
                  child: SizedBox.square(
                    dimension: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                )
              else
                IconButton(
                  onPressed: state.loadPlan,
                  icon: const Icon(Icons.refresh),
                  tooltip: 'New plan',
                ),
            ],
          ),
          if (plan == null)
            Text(
              state.planError ?? 'Planning your next lesson…',
              style: const TextStyle(color: HanziColors.muted),
            )
          else ...[
            Text(
              plan.topic,
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            ),
            Text(
              state.planError ?? plan.message,
              style: const TextStyle(color: HanziColors.muted),
            ),
            const SizedBox(height: 8),
            for (final step in state.stepsToDo) _StepTile(step),
            if (state.stepsToDo.isEmpty)
              FilledButton.tonalIcon(
                onPressed: state.planning ? null : state.loadPlan,
                icon: const Icon(Icons.check),
                label: const Text('All done! Plan the next lesson'),
              )
            else if (!plan.byAgent)
              const Padding(
                padding: EdgeInsets.only(top: 4),
                child: Text(
                  'Made by simple rules: the AI tutor is off or didn’t answer.',
                  style: TextStyle(fontSize: 12, color: HanziColors.muted),
                ),
              ),
          ],
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed: () => openPage(context, const TutorPage()),
            icon: const Icon(Icons.chat_bubble_outline),
            label: const Text('Ask the tutor'),
          ),
        ],
      ),
    );
  }
}

class _StepTile extends StatelessWidget {
  const _StepTile(this.step);

  final TutorStep step;

  Future<void> _open(BuildContext context) async {
    if (step.kind == 'review') {
      return openPage(context, const ReviewPage());
    }
    if (step.kind == 'find') return captureWord(context);
    final state = context.read<AppState>();
    final word = state.wordByHan(step.word);
    if (word == null) return; // deleted since the plan was made
    switch (step.kind) {
      case 'speak':
        await openPage(context, PronunciationPage(word: word));
      case 'write':
        await tryOrTell(context, () async {
          final lesson = await state.ai.lesson(word.han);
          if (!context.mounted) return;
          await openPage(
            context,
            WritingPage(word: word, characters: lesson.characters),
          );
        });
      default:
        await openPage(context, WordPage(word: word));
    }
  }

  @override
  Widget build(BuildContext context) {
    final (icon, title) = switch (step.kind) {
      'review' => (Icons.replay, 'Review your words'),
      'speak' => (Icons.mic_none, 'Say ${step.word}'),
      'write' => (Icons.edit_outlined, 'Write ${step.word}'),
      'find' => (Icons.photo_camera_outlined, 'Find ${step.word}'),
      _ => (Icons.menu_book_outlined, 'Read about ${step.word}'),
    };
    final meaning = step.word.isEmpty
        ? ''
        : '${step.pinyin} · ${step.english}\n';
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: Icon(icon, color: HanziColors.action),
      title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
      subtitle: Text('$meaning${step.reason}'),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => _open(context),
    );
  }
}
