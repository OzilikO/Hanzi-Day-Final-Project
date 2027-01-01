import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/lesson.dart';
import '../models/word.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'pronunciation_page.dart';
import 'strokes.dart';
import 'theme.dart';
import 'widgets.dart';
import 'writing_page.dart';

/// The lesson of one word: meaning, use, characters, then say and write it.
/// It opens right after a photo is saved, and from every list of words.
class WordPage extends StatefulWidget {
  const WordPage({super.key, required this.word, this.isNew = false});

  final SavedWord word;
  final bool isNew;

  @override
  State<WordPage> createState() => _WordPageState();
}

class _WordPageState extends State<WordPage> {
  Lesson? _lesson;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _error = null);
    try {
      final lesson = await context.read<AppState>().ai.lesson(widget.word.han);
      if (mounted) setState(() => _lesson = lesson);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  Future<void> _delete() async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Delete ${widget.word.han}?'),
        content: const Text('Its photo and results are deleted too.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    final state = context.read<AppState>();
    final deleted = await tryOrTell(
      context,
      () => state.deleteWord(widget.word),
    );
    if (deleted && mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final word = widget.word;
    final lesson = _lesson;
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.isNew ? 'New word saved' : 'Word'),
        actions: [
          IconButton(
            onPressed: _delete,
            icon: const Icon(Icons.delete_outline),
            tooltip: 'Delete word',
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
          children: [
            if (word.hasPhoto) WholePhoto.ofWord(context, word),
            const SizedBox(height: 12),
            PaperCard(
              child: Column(
                children: [
                  WordHeadline(
                    han: word.han,
                    pinyin: word.pinyin,
                    english: word.english,
                  ),
                  SpeakButton(word.han),
                ],
              ),
            ),
            const SizedBox(height: 12),
            if (_error case final error?)
              MessageCard(
                icon: Icons.cloud_off_outlined,
                title: 'The lesson was not loaded',
                text: error,
                button: 'Try again',
                onPressed: _load,
              )
            else if (lesson == null)
              const Center(child: CircularProgressIndicator())
            else ...[
              Row(
                children: [
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: () =>
                          openPage(context, PronunciationPage(word: word)),
                      icon: const Icon(Icons.mic_none),
                      label: const Text('Say it'),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: () => openPage(
                        context,
                        WritingPage(word: word, characters: lesson.characters),
                      ),
                      icon: const Icon(Icons.edit_outlined),
                      label: const Text('Write it'),
                    ),
                  ),
                ],
              ),
              if (lesson.measure case final phrase?)
                _PhraseCard(
                  title: 'Counting it',
                  phrase: phrase,
                  note:
                      'In Chinese a measure word goes between the number and '
                      'the thing.',
                ),
              if (lesson.example case final phrase?)
                _PhraseCard(title: 'In a sentence', phrase: phrase),
              const SizedBox(height: 18),
              const Overline('The characters'),
              for (final character in lesson.characters)
                Padding(
                  padding: const EdgeInsets.only(top: 10),
                  child: _CharacterCard(character),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class _PhraseCard extends StatelessWidget {
  const _PhraseCard({required this.title, required this.phrase, this.note});

  final String title;
  final Phrase phrase;
  final String? note;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 12),
    child: PaperCard(
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Overline(title),
                const SizedBox(height: 6),
                Text(
                  phrase.pinyin,
                  style: const TextStyle(color: HanziColors.muted),
                ),
                Han(phrase.han),
                if (phrase.english.isNotEmpty) Text(phrase.english),
                if (note case final note?)
                  Text(note, style: const TextStyle(color: HanziColors.muted)),
              ],
            ),
          ),
          SpeakButton(phrase.han),
        ],
      ),
    ),
  );
}

class _CharacterCard extends StatelessWidget {
  const _CharacterCard(this.character);

  final CharacterInfo character;

  @override
  Widget build(BuildContext context) => PaperCard(
    padding: const EdgeInsets.all(12),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (character.strokes.isNotEmpty)
          StrokeOrder(character)
        else
          SizedBox(
            width: 110,
            child: Center(child: Han(character.han, size: 64)),
          ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                character.pinyin,
                style: const TextStyle(
                  color: HanziColors.action,
                  fontWeight: FontWeight.w700,
                ),
              ),
              if (character.meaning.isNotEmpty) Text(character.meaning),
              if (character.radical.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  'Radical ${character.radical} · '
                  '${character.strokes.length} strokes',
                  style: const TextStyle(color: HanziColors.muted),
                ),
              ],
              if (character.strokes.isNotEmpty)
                const Text(
                  'Tap the square to see the stroke order again.',
                  style: TextStyle(fontSize: 12, color: HanziColors.muted),
                ),
            ],
          ),
        ),
      ],
    ),
  );
}
