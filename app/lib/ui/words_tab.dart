import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'capture.dart';
import 'theme.dart';
import 'widgets.dart';
import 'word_page.dart';

/// The notebook: every saved word, with search and a filter.
class WordsTab extends StatefulWidget {
  const WordsTab({super.key});

  @override
  State<WordsTab> createState() => _WordsTabState();
}

class _WordsTabState extends State<WordsTab> {
  static const _stages = {
    null: 'All',
    'new': 'New',
    'learning': 'Learning',
    'mastered': 'Mastered',
  };

  String _query = '';
  String? _stage;

  @override
  Widget build(BuildContext context) {
    final all = context.select((AppState state) => state.words);
    final shown = [
      for (final word in all)
        if ((_stage == null || word.stage == _stage) && word.matches(_query))
          word,
    ];
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Overline('Your collection'),
        const Text(
          'Words',
          style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 12),
        if (all.isEmpty)
          MessageCard(
            icon: Icons.menu_book_outlined,
            title: 'No words yet',
            text:
                'Photograph something around you to save your first '
                'Chinese word.',
            button: 'Capture a word',
            onPressed: () => captureWord(context),
          )
        else ...[
          TextField(
            onChanged: (text) => setState(() => _query = text),
            decoration: const InputDecoration(
              hintText: 'Search: 杯, beizi or cup',
              prefixIcon: Icon(Icons.search),
            ),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 6,
            children: [
              for (final MapEntry(key: stage, value: label) in _stages.entries)
                ChoiceChip(
                  label: Text(label),
                  selected: _stage == stage,
                  onSelected: (_) => setState(() => _stage = stage),
                ),
            ],
          ),
          const SizedBox(height: 8),
          if (shown.isEmpty)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Text('No matching words', textAlign: TextAlign.center),
            ),
          for (final word in shown)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: PaperCard(
                padding: const EdgeInsets.all(10),
                onTap: () => openPage(context, WordPage(word: word)),
                child: Row(
                  children: [
                    WordPhoto(word: word),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Han(word.han),
                          Text(
                            '${word.pinyin} · ${word.english}',
                            style: const TextStyle(color: HanziColors.muted),
                          ),
                        ],
                      ),
                    ),
                    if (word.stage != 'new')
                      Semantics(
                        label: '${word.strength} percent remembered',
                        child: SizedBox(
                          width: 44,
                          child: LinearProgressIndicator(
                            value: word.strength / 100,
                            minHeight: 6,
                            borderRadius: BorderRadius.circular(6),
                            color: HanziColors.jade,
                            backgroundColor: HanziColors.line,
                          ),
                        ),
                      ),
                    SpeakButton(word.han),
                  ],
                ),
              ),
            ),
        ],
      ],
    );
  }
}
