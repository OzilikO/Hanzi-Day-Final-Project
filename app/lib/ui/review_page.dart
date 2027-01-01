import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/word.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'theme.dart';
import 'widgets.dart';
import 'word_page.dart';

/// Spaced review: remember the word, look at the answer, rate yourself. The
/// cloud server (FSRS) decides when the word comes back.
class ReviewPage extends StatefulWidget {
  const ReviewPage({super.key});

  @override
  State<ReviewPage> createState() => _ReviewPageState();
}

class _ReviewPageState extends State<ReviewPage> {
  late final AppState _state = context.read<AppState>();
  List<SavedWord>? _queue; // null while loading
  int _total = 0;
  int _done = 0;
  bool _revealed = false;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _error = null);
    try {
      final words = await _state.cloud.reviews();
      if (!mounted) return;
      setState(() {
        _queue = [...words];
        _total = words.length;
      });
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  Future<void> _rate(String rating) async {
    final queue = _queue!;
    setState(() => _busy = true);
    await tryOrTell(context, () async {
      final updated = await _state.cloud.review(queue.first.id, rating);
      if (!mounted) return;
      setState(() {
        queue.removeAt(0);
        if (rating == 'again') {
          queue.add(updated); // once more at the end of this session
        } else {
          _done++;
        }
        _revealed = false;
      });
      if (queue.isEmpty) await _state.refresh();
    });
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) => PopScope(
    // Left early: the numbers on the Today tab have changed too.
    onPopInvokedWithResult: (_, _) {
      if (_done > 0 && _queue!.isNotEmpty) _state.refresh();
    },
    child: Scaffold(
      appBar: AppBar(title: const Text('Review')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: _content(),
        ),
      ),
    ),
  );

  List<Widget> _content() {
    if (_error case final error?) {
      return [
        MessageCard(
          icon: Icons.cloud_off_outlined,
          title: 'The review was not loaded',
          text: error,
          button: 'Try again',
          onPressed: _load,
        ),
      ];
    }
    final queue = _queue;
    if (queue == null) {
      return const [Center(child: CircularProgressIndicator())];
    }
    if (queue.isEmpty) {
      return [
        MessageCard(
          icon: Icons.check_circle_outline,
          title: _total == 0 ? 'Nothing to review now' : 'Review complete',
          text: _total == 0
              ? 'Your words come back here at the right time.'
              : _total == 1
              ? 'You reviewed 1 word.'
              : 'You reviewed $_total words.',
          button: 'Back',
          onPressed: () => Navigator.pop(context),
        ),
      ];
    }
    final word = queue.first;
    return [
      Row(
        children: [
          const Expanded(child: Text('What does it mean? How do you say it?')),
          const SizedBox(width: 12),
          Text('$_done / $_total'),
        ],
      ),
      const SizedBox(height: 8),
      LinearProgressIndicator(
        value: _done / _total,
        minHeight: 7,
        borderRadius: BorderRadius.circular(8),
        backgroundColor: HanziColors.line,
      ),
      const SizedBox(height: 16),
      PaperCard(
        padding: const EdgeInsets.symmetric(vertical: 26, horizontal: 16),
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 210),
          child: Center(
            child: _revealed
                ? Column(
                    children: [
                      if (word.hasPhoto) ...[
                        WholePhoto.ofWord(context, word, maxPart: 0.3),
                        const SizedBox(height: 12),
                      ],
                      WordHeadline(
                        han: word.han,
                        pinyin: word.pinyin,
                        english: word.english,
                      ),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          SpeakButton(word.han),
                          TextButton(
                            onPressed: () =>
                                openPage(context, WordPage(word: word)),
                            child: const Text('See the lesson'),
                          ),
                        ],
                      ),
                    ],
                  )
                : FittedBox(child: Han(word.han, size: 72)),
          ),
        ),
      ),
      const SizedBox(height: 16),
      if (!_revealed)
        FilledButton(
          onPressed: () => setState(() => _revealed = true),
          child: const Text('Show the answer'),
        )
      else
        Row(
          children: [
            for (final (rating, label, color) in const [
              ('again', 'Again', HanziColors.action),
              ('hard', 'Hard', HanziColors.amber),
              ('good', 'Good', HanziColors.jade),
              ('easy', 'Easy', HanziColors.jade),
            ])
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 3),
                  child: OutlinedButton(
                    onPressed: _busy ? null : () => _rate(rating),
                    style: OutlinedButton.styleFrom(
                      foregroundColor: color,
                      padding: const EdgeInsets.symmetric(vertical: 10),
                    ),
                    child: Column(
                      children: [
                        Text(label),
                        Text(
                          word.intervals[rating] ?? '',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w400,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
          ],
        ),
    ];
  }
}
