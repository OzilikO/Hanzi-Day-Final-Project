import 'dart:math';

import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/lesson.dart';
import '../models/word.dart';
import '../services/handwriting.dart';
import '../services/stroke_check.dart';
import '../state/app_state.dart';
import 'air_square.dart';
import 'strokes.dart';
import 'theme.dart';
import 'widgets.dart';

/// How well a character is written: whether the handwriting model can read it,
/// and what the comparison with the model strokes found.
class WritingResult {
  WritingResult({
    required this.character,
    required List<String> candidates,
    required this.written,
    required this.check,
  }) : rank = candidates.indexOf(character.han);

  final CharacterInfo character;
  final int written; // number of strokes
  final int rank; // 0: the model's first guess, -1: not among its guesses

  final StrokeCheck check;

  /// More than three things at once are too many to learn from.
  List<StrokeTip> get tips => check.tips.take(3).toList();

  int get _readable => switch (rank) {
    0 => 100,
    > 0 && < 5 => 70,
    _ => 0,
  };

  int get score => max(0, _readable - 10 * tips.length);

  String get status => switch (_readable) {
    0 => 'fail',
    100 when tips.isEmpty => 'good',
    _ => 'warn',
  };

  String get feedback {
    final expected = character.strokes.length;
    return [
      switch (_readable) {
        100 => 'The model reads it as ${character.han}.',
        70 => 'Almost: it also looks like another character.',
        _ => 'The model does not read ${character.han}. Follow the hint.',
      },
      if (expected != 0 && expected != written)
        'You wrote $written strokes, it has $expected.',
      for (final tip in tips) '• ${tip.text}',
    ].join('\n');
  }

  Map<String, dynamic> toJson() => {
    'han': character.han,
    'status': status,
    'strokes': written,
    'expected_strokes': character.strokes.length,
    'tips': [for (final tip in tips) tip.text],
  };
}

/// Write the characters of a word one after the other: with the finger on the
/// screen, or in the air in front of the camera.
class WritingPage extends StatefulWidget {
  const WritingPage({super.key, required this.word, required this.characters});

  final SavedWord word;
  final List<CharacterInfo> characters;

  @override
  State<WritingPage> createState() => _WritingPageState();
}

class _WritingPageState extends State<WritingPage> {
  late final _shapes = [for (final c in widget.characters) StrokeShapes(c)];
  final List<WritingResult> _results = [];
  final List<List<InkPoint>> _ink = [];
  int _index = 0;
  bool _hint = true;
  bool _busy = false;
  bool _saved = false;
  bool _inTheAir = false;
  int? _pointer; // the finger that writes; a second one is ignored

  CharacterInfo get _character => widget.characters[_index];
  bool get _checked => _results.length > _index;

  void _add(Offset position, double size, {bool newStroke = false}) {
    final InkPoint point = (
      x: (position.dx / size).clamp(0, 1).toDouble(),
      y: (position.dy / size).clamp(0, 1).toDouble(),
      t: DateTime.now().millisecondsSinceEpoch,
    );
    setState(() => newStroke ? _ink.add([point]) : _ink.last.add(point));
  }

  Future<void> _check() async {
    setState(() => _busy = true);
    final messenger = ScaffoldMessenger.of(context);
    try {
      final candidates = await context.read<AppState>().handwriting.recognize([
        for (final stroke in _ink)
          [for (final p in stroke) (x: p.x * 1000, y: p.y * 1000, t: p.t)],
      ], size: 1000);
      if (!mounted) return;
      setState(
        () => _results.add(
          WritingResult(
            character: _character,
            candidates: candidates,
            written: _ink.length,
            check: StrokeCheck(
              _character,
              [
                for (final stroke in _ink)
                  [for (final p in stroke) Offset(p.x, p.y)],
              ],
              limits: _inTheAir ? StrokeLimits.inTheAir : const StrokeLimits(),
            ),
          ),
        ),
      );
    } on Exception {
      messenger.showSnackBar(_modelProblem);
    } on StateError {
      messenger.showSnackBar(_modelProblem);
    }
    if (mounted) setState(() => _busy = false);
  }

  static const _modelProblem = SnackBar(
    content: Text(
      'The handwriting model is not ready. It is downloaded the first time, '
      'so check the internet connection.',
    ),
  );

  void _again() => setState(() {
    _results.removeLast();
    _ink.clear();
  });

  Future<void> _next() async {
    if (_index < widget.characters.length - 1) {
      setState(() {
        _index++;
        _ink.clear();
      });
      return;
    }
    if (!_saved) {
      setState(() => _busy = true);
      final state = context.read<AppState>();
      final total = _results.fold(0, (sum, r) => sum + r.score);
      _saved = await tryOrTell(
        context,
        () => state.cloud.savePractice(
          widget.word.id,
          kind: 'writing',
          score: (total / _results.length).round(),
          details: [for (final r in _results) r.toJson()],
        ),
      );
      if (!mounted) return;
      setState(() => _busy = false);
      if (!_saved) return; // stay, so nothing is lost
      await state.refresh();
    }
    if (mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final count = widget.characters.length;
    final shapes = _shapes[_index];
    final last = _index == count - 1;
    return Scaffold(
      appBar: AppBar(title: Text('Write it · ${_index + 1} of $count')),
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, page) => ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _character.pinyin,
                          style: const TextStyle(
                            color: HanziColors.action,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        Text(
                          _character.meaning.isEmpty
                              ? widget.word.english
                              : _character.meaning,
                          style: const TextStyle(color: HanziColors.muted),
                        ),
                      ],
                    ),
                  ),
                  Text(
                    shapes.count == 0
                        ? '${_ink.length} strokes'
                        : 'Stroke ${_ink.length} of ${shapes.count}',
                  ),
                ],
              ),
              const SizedBox(height: 12),
              SegmentedButton<bool>(
                segments: const [
                  ButtonSegment(
                    value: false,
                    icon: Icon(Icons.touch_app_outlined),
                    label: Text('On the screen'),
                  ),
                  ButtonSegment(
                    value: true,
                    icon: Icon(Icons.back_hand_outlined),
                    label: Text('In the air'),
                  ),
                ],
                selected: {_inTheAir},
                onSelectionChanged: _checked || _busy
                    ? null
                    : (choice) => setState(() {
                        _inTheAir = choice.single;
                        _pointer = null;
                        _ink.clear();
                      }),
              ),
              const SizedBox(height: 12),
              if (_inTheAir)
                AirSquare(
                  // What the rest of the page leaves free: the buttons must be in
                  // reach, because nobody can scroll while writing with both hands.
                  maxHeight: max(240, page.maxHeight - 330),
                  paper: _paper(shapes),
                  writing: !_checked && !_busy,
                  onPoint: (point, {required newStroke}) =>
                      _add(point, 1, newStroke: newStroke),
                )
              else
                _square(shapes),
              const SizedBox(height: 12),
              if (!_checked) ...[
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: _ink.isEmpty || _busy
                            ? null
                            : () => setState(_ink.removeLast),
                        child: const Text('Undo'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () => setState(() => _hint = !_hint),
                        child: Text(_hint ? 'Hide hint' : 'Show hint'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton(
                        onPressed: _ink.isEmpty || _busy
                            ? null
                            : () => setState(_ink.clear),
                        child: const Text('Clear'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                FilledButton(
                  onPressed: _ink.isEmpty || _busy ? null : _check,
                  child: Text(_busy ? 'Reading your writing…' : 'Check'),
                ),
              ] else ...[
                FeedbackBox(
                  status: _results[_index].status,
                  title: _character.han,
                  text: _results[_index].feedback,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: _busy ? null : _again,
                        child: const Text('Try again'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: FilledButton(
                        onPressed: _busy ? null : _next,
                        child: Text(last ? 'Finish' : 'Next character'),
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  /// The hint shows the character in gray and the next stroke in red.
  /// After the check, the strokes of the tips are red.
  StrokePainter _paper(StrokeShapes shapes) => StrokePainter(
    shapes: shapes,
    guide: _hint || _checked,
    highlight: _hint && !_checked ? _ink.length : null,
    ink: _ink,
    tips: _checked ? _results[_index].tips : const [],
    matches: _checked ? _results[_index].check.matches : const [],
  );

  Widget _square(StrokeShapes shapes) => AspectRatio(
    aspectRatio: 1,
    child: LayoutBuilder(
      builder: (context, box) {
        final size = box.maxWidth;
        return Container(
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            color: HanziColors.card,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: HanziColors.line),
          ),
          child: RawGestureDetector(
            // Takes the touch at once, so the page does not scroll instead.
            gestures: {
              EagerGestureRecognizer:
                  GestureRecognizerFactoryWithHandlers<EagerGestureRecognizer>(
                    EagerGestureRecognizer.new,
                    (_) {},
                  ),
            },
            child: Listener(
              behavior: HitTestBehavior.opaque,
              onPointerDown: (event) {
                if (_checked || _busy || _pointer != null) return;
                _pointer = event.pointer;
                HapticFeedback.selectionClick();
                _add(event.localPosition, size, newStroke: true);
              },
              onPointerMove: (event) {
                if (event.pointer == _pointer) _add(event.localPosition, size);
              },
              onPointerUp: (event) {
                if (event.pointer == _pointer) _pointer = null;
              },
              onPointerCancel: (event) {
                if (event.pointer == _pointer) _pointer = null;
              },
              child: Semantics(
                label: 'Writing area for ${_character.han}',
                child: CustomPaint(
                  painter: _paper(shapes),
                  size: Size.square(size),
                ),
              ),
            ),
          ),
        );
      },
    ),
  );
}
