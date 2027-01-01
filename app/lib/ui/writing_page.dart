import 'dart:math';

import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/lesson.dart';
import '../models/results.dart';
import '../models/word.dart';
import '../services/api_client.dart';
import '../services/handwriting.dart';
import '../services/stroke_check.dart';
import '../state/app_state.dart';
import 'air_square.dart';
import 'photo_picker.dart';
import 'strokes.dart';
import 'theme.dart';
import 'widgets.dart';

/// How well a character is written: whether the handwriting model can read it,
/// and what the comparison with the model strokes found.
class WritingResult {
  WritingResult({
    required this.character,
    required this.candidates,
    required this.written,
    required this.check,
    this.photo,
  }) : rank = candidates.indexOf(character.han);

  WritingResult.onPaper(CharacterInfo character, WritingPhoto photo)
    : this(
        character: character,
        candidates: photo.candidates,
        written: photo.strokes.nonNulls.length + photo.extra.length,
        check: StrokeCheck.onPaper(
          character,
          photo.strokes,
          extra: photo.extra,
        ),
        photo: photo,
      );

  final CharacterInfo character;
  final List<String> candidates; // what the model reads, best first
  final WritingPhoto? photo; // null: written in the app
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
        70 => 'Almost: it looks more like ${candidates.first}.',
        _ when candidates.isEmpty =>
          'The model can not read it. Use the trace or the hints.',
        _ =>
          'The model reads ${candidates.first}, not ${character.han}. Use the '
              'trace or the hints.',
      },
      if (photo != null && expected != 0 && photo!.strokes.isEmpty)
        'The strokes can not be told apart, so there are no tips on them.',
      // In a photo only the strokes themselves tell that, see the tips.
      if (photo == null && expected != 0 && expected != written)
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

enum _Way { screen, air, paper }

/// Write the characters of a word one after the other: with the finger on the
/// screen, in the air in front of the camera, or on paper for a photo.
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
  bool _trace = true; // the whole character in gray
  int? _hint; // the stroke that is shown because the learner asked for it
  bool _busy = false;
  bool _saved = false;
  _Way _way = _Way.screen;
  int? _pointer; // the finger that writes; a second one is ignored

  CharacterInfo get _character => widget.characters[_index];
  bool get _checked => _results.length > _index;

  /// The stroke to write now; on paper nobody knows, so one after the other.
  int get _nextStroke => _way == _Way.paper
      ? (_hint == null ? 0 : (_hint! + 1) % _shapes[_index].count)
      : _ink.length;

  /// While the stroke is written its hint stays, and the one after it is not
  /// shown.
  bool get _hintFits =>
      _hint != null &&
      (_way == _Way.paper || _hint == _ink.length || _hint == _ink.length - 1);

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
              limits: _way == _Way.air
                  ? StrokeLimits.inTheAir
                  : const StrokeLimits(),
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

  Future<void> _photograph(ImageSource source) async {
    final photo = await pickPhoto(context, source);
    if (photo == null || !mounted) return;
    setState(() => _busy = true);
    final ai = context.read<AppState>().ai;
    // The message about the last photo would cover the buttons.
    final messenger = ScaffoldMessenger.of(context)..removeCurrentSnackBar();
    try {
      final read = await ai.readHandwriting(_character.han, photo);
      if (!mounted) return;
      setState(() => _results.add(WritingResult.onPaper(_character, read)));
    } on ApiException catch (error) {
      messenger.showSnackBar(SnackBar(content: Text(error.message)));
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
    _hint = null;
  });

  Future<void> _next() async {
    if (_index < widget.characters.length - 1) {
      setState(() {
        _index++;
        _ink.clear();
        _hint = null;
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
                    _way == _Way.paper
                        ? '${shapes.count} strokes'
                        : shapes.count == 0
                        ? '${_ink.length} strokes'
                        : 'Stroke ${_ink.length} of ${shapes.count}',
                  ),
                ],
              ),
              const SizedBox(height: 12),
              SegmentedButton<_Way>(
                showSelectedIcon: false,
                segments: const [
                  ButtonSegment(
                    value: _Way.screen,
                    icon: Icon(Icons.touch_app_outlined),
                    label: Text('Screen'),
                    tooltip: 'Write on the screen',
                  ),
                  ButtonSegment(
                    value: _Way.air,
                    icon: Icon(Icons.back_hand_outlined),
                    label: Text('Air'),
                    tooltip: 'Write in the air',
                  ),
                  ButtonSegment(
                    value: _Way.paper,
                    icon: Icon(Icons.photo_camera_outlined),
                    label: Text('Photo'),
                    tooltip: 'Write on paper and take a photo',
                  ),
                ],
                selected: {_way},
                onSelectionChanged: _checked || _busy
                    ? null
                    : (choice) => setState(() {
                        _way = choice.single;
                        _pointer = null;
                        _hint = null;
                        _ink.clear();
                      }),
              ),
              const SizedBox(height: 12),
              if (_way == _Way.paper)
                _sheet(shapes)
              else if (_way == _Way.air)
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
                _tools(shapes),
                const SizedBox(height: 10),
                if (_way == _Way.paper)
                  _photoButtons()
                else
                  FilledButton(
                    onPressed: _ink.isEmpty || _busy ? null : _check,
                    child: Text(_busy ? _reading : 'Check'),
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

  static const _reading = 'Reading your writing…';

  Widget _tools(StrokeShapes shapes) {
    final style = OutlinedButton.styleFrom(
      padding: const EdgeInsets.symmetric(horizontal: 8),
    );
    final empty = _ink.isEmpty || _busy;
    return Row(
      children: [
        if (_way != _Way.paper) ...[
          for (final (name, icon, change) in [
            ('Undo', Icons.undo, _ink.removeLast),
            ('Clear', Icons.delete_outline, _ink.clear),
          ]) ...[
            SizedBox(
              width: 50,
              child: Tooltip(
                message: name,
                child: OutlinedButton(
                  style: style,
                  onPressed: empty
                      ? null
                      : () => setState(() {
                          change();
                          _hint = null;
                        }),
                  child: Icon(icon, semanticLabel: name),
                ),
              ),
            ),
            const SizedBox(width: 8),
          ],
        ],
        Expanded(
          flex: 2,
          child: OutlinedButton.icon(
            style: style,
            onPressed: _nextStroke < shapes.count
                ? () => setState(() => _hint = _nextStroke)
                : null,
            icon: const Icon(Icons.lightbulb_outline, size: 20),
            label: const Text('Hint'),
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          flex: 3,
          child: OutlinedButton.icon(
            style: style,
            onPressed: shapes.count == 0
                ? null
                : () => setState(() => _trace = !_trace),
            icon: Icon(
              _trace
                  ? Icons.visibility_off_outlined
                  : Icons.visibility_outlined,
              size: 20,
            ),
            label: Text(_trace ? 'Hide trace' : 'Show trace'),
          ),
        ),
      ],
    );
  }

  Widget _photoButtons() => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      FilledButton.icon(
        onPressed: _busy ? null : () => _photograph(ImageSource.camera),
        icon: const Icon(Icons.photo_camera_outlined),
        label: Text(_busy ? _reading : 'Take a photo'),
      ),
      TextButton(
        onPressed: _busy ? null : () => _photograph(ImageSource.gallery),
        child: const Text('Choose from the gallery'),
      ),
      Text(
        'Write ${_character.han} on paper with a dark pen, large and alone. '
        'Hold the phone straight above it.',
        textAlign: TextAlign.center,
        style: const TextStyle(color: HanziColors.muted),
      ),
    ],
  );

  /// The model to copy, and after the check the writing from the photo over it.
  Widget _sheet(StrokeShapes shapes) {
    final result = _checked ? _results[_index] : null;
    return AspectRatio(
      aspectRatio: 1,
      child: Container(
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(
          color: HanziColors.card,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: HanziColors.line),
        ),
        child: Semantics(
          label: result == null
              ? 'How ${_character.han} is written'
              : 'Your writing of ${_character.han}',
          child: CustomPaint(
            painter: StrokePainter(
              shapes: shapes,
              guide: _trace || result != null,
              highlight: result == null && _hintFits ? _hint : null,
              tips: result?.tips ?? const [],
            ),
            foregroundPainter: result == null
                ? null
                : StrokePainter(
                    onPaper: true,
                    ink: [
                      for (final line in [
                        ...result.photo!.strokes.nonNulls,
                        ...result.photo!.extra,
                      ])
                        [for (final p in line) (x: p.dx, y: p.dy, t: 0)],
                    ],
                    tips: result.tips,
                    matches: result.check.matches,
                  ),
            child: result == null
                ? const SizedBox.expand()
                : Image.memory(result.photo!.picture, gaplessPlayback: true),
          ),
        ),
      ),
    );
  }

  /// The trace is the character in gray, the hint one stroke in red.
  /// After the check, the strokes of the tips are red.
  StrokePainter _paper(StrokeShapes shapes) => StrokePainter(
    shapes: shapes,
    guide: _trace || _checked,
    highlight: _hintFits && !_checked ? _hint : null,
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
                if (event.pointer != _pointer) return;
                _pointer = null;
                setState(() => _hint = null); // that stroke is written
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
