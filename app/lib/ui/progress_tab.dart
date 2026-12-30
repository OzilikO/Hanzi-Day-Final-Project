import 'dart:math';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'theme.dart';
import 'widgets.dart';
import 'word_page.dart';

/// The learning journal: this week, averages, hardest words, interests.
class ProgressTab extends StatelessWidget {
  const ProgressTab({super.key});

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final progress = state.progress!;
    final hardest = progress.hardest
        .map(state.wordById)
        .nonNulls
        .toList(growable: false);
    String percent(int? value) => value == null ? '–' : '$value%';
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Overline('Learning journal'),
        const Text(
          'Progress',
          style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 12),
        _WeekChart(progress.week),
        const SizedBox(height: 12),
        Row(
          children: [
            _Number('${progress.totalWords}', 'Words'),
            _Number('${progress.stages['mastered']}', 'Mastered'),
            _Number(percent(progress.writingAverage), 'Writing'),
            _Number(percent(progress.pronunciationAverage), 'Speaking'),
          ],
        ),
        if (hardest.isNotEmpty) ...[
          const SizedBox(height: 18),
          const Text(
            'Practise these again',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
          for (final word in hardest)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: WordPhoto(word: word),
              title: Han(word.han),
              subtitle: Text('${word.pinyin} · ${word.english}'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => openPage(context, WordPage(word: word)),
            ),
        ],
        if (progress.interests.isNotEmpty) ...[
          const SizedBox(height: 18),
          const Text(
            'What you photograph most',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final (category, count) in progress.interests)
                Chip(label: Text('$category · $count')),
            ],
          ),
        ],
      ],
    );
  }
}

class _Number extends StatelessWidget {
  const _Number(this.value, this.label);

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3),
      child: PaperCard(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
        child: Column(
          children: [
            Text(
              value,
              style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w800),
            ),
            FittedBox(
              child: Text(
                label,
                style: const TextStyle(color: HanziColors.muted),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

/// New words per day, for the last seven days.
class _WeekChart extends StatelessWidget {
  const _WeekChart(this.week);

  final List<(DateTime, int)> week;

  static const _days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  @override
  Widget build(BuildContext context) {
    final most = week.map((day) => day.$2).reduce(max);
    final total = week.fold(0, (sum, day) => sum + day.$2);
    return PaperCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'New words this week',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
          Text(
            '$total',
            style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 10),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              for (final (i, (date, words)) in week.indexed)
                Expanded(
                  child: Column(
                    children: [
                      Text(
                        words == 0 ? '' : '$words',
                        style: const TextStyle(fontSize: 12),
                      ),
                      Container(
                        height: 3 + 70 * (most == 0 ? 0 : words / most),
                        margin: const EdgeInsets.symmetric(horizontal: 7),
                        decoration: BoxDecoration(
                          color: words == 0
                              ? HanziColors.line
                              : i == week.length - 1
                              ? HanziColors.action
                              : const Color(0xFF91AE9B),
                          borderRadius: const BorderRadius.vertical(
                            top: Radius.circular(5),
                          ),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        _days[date.weekday - 1],
                        style: const TextStyle(
                          fontSize: 12,
                          color: HanziColors.muted,
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}
