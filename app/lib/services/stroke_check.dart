import 'dart:math';
import 'dart:ui';

import '../models/lesson.dart';

enum TipKind { missing, extra, order, direction, part, stroke, whole }

/// One thing to do better.
class StrokeTip {
  const StrokeTip(this.kind, this.text, this.strokes, {this.size = 0});

  final TipKind kind;
  final String text;
  final Set<int> strokes; // of the character, or of the ink for "extra"
  final double size; // how big the mistake is: 1 is just at the limit
}

/// How far a stroke or a part may be from the model character. Nobody writes
/// like the printed character, so the limits are wide. They were chosen with
/// 6,763 characters that a person wrote, see docs/report-notes.md.
class StrokeLimits {
  const StrokeLimits({
    this.length = 1.5,
    this.shift = 0.12,
    this.slant = 25,
    this.partSize = 1.3,
    this.gap = 0.1,
  });

  /// A hand in the air is less steady than a finger on the glass. Chosen by
  /// feeling, not measured.
  static const inTheAir = StrokeLimits(
    length: 1.8,
    shift: 0.16,
    slant: 35,
    partSize: 1.5,
    gap: 0.14,
  );

  final double length; // so many times longer or shorter
  final double shift; // of the width of the character
  final double slant; // degrees
  final double partSize; // so many times bigger or smaller
  final double gap; // of the width of the character
}

/// Compares written strokes with the model strokes of a character: order,
/// direction, and the size and place of every stroke and part.
///
/// The learner may write the character smaller or beside the middle: it is first
/// moved and stretched over the model, so the rest is about its proportions.
class StrokeCheck {
  /// [ink]: the written strokes, from (0, 0) at the top left of the square to
  /// (1, 1).
  StrokeCheck(
    this.character,
    List<List<Offset>> ink, {
    this.limits = const StrokeLimits(),
  }) : _onPaper = false,
       _model = _modelOf(character),
       _ink = [for (final stroke in ink) _evenly(stroke)] {
    if (_model.isEmpty || _ink.isEmpty) return;
    _match();
    _check();
  }

  /// The strokes that the AI server found in a photo: it knows already which is
  /// which. A photo does not show their order and direction.
  StrokeCheck.onPaper(
    this.character,
    List<List<Offset>?> strokes, {
    List<List<Offset>> extra = const [],
    this.limits = const StrokeLimits(),
  }) : _onPaper = true,
       _model = _modelOf(character),
       _ink = [
         for (final stroke in strokes.nonNulls) _evenly(stroke),
         for (final line in extra) _evenly(line),
       ] {
    if (strokes.nonNulls.isEmpty || strokes.length != _model.length) return;
    matches = [
      for (final (j, stroke) in strokes.indexed)
        if (stroke != null) j,
      for (final _ in extra) null,
    ];
    _fit = _fitTo(matches);
    _layOver();
    _check();
  }

  void _check() {
    _countAndOrder();
    _parts();
    _strokes();
    _whole();
  }

  static List<List<Offset>> _modelOf(CharacterInfo character) => [
    for (final median in character.medians)
      _evenly([
        for (final (x, y) in median) Offset(x / 1024, (900 - y) / 1024),
      ]),
  ];

  static const _points = 16; // of every stroke, at equal distances
  static const _unlike = 0.4; // farther on average: not the same stroke

  final CharacterInfo character;
  final StrokeLimits limits;
  final bool _onPaper;
  final List<List<Offset>> _model;
  final List<List<Offset>> _ink;

  /// The most important one first.
  final tips = <StrokeTip>[];

  /// For every written stroke the stroke of the character it is; null: none.
  late List<int?> matches = List.filled(_ink.length, null);

  /// The written strokes over the model, by the number of the model stroke.
  final _written = <int, List<Offset>>{};
  _Fit _fit = const _Fit(1, 1, Offset.zero, Offset.zero);

  // ---- which stroke is which ----

  void _match() {
    final all = [for (final stroke in _ink) ...stroke];
    final model = [for (final stroke in _model) ...stroke];
    var best = double.infinity;
    // Two starts: the ink as it is (it follows the hint), and moved over the
    // model (it is smaller or somewhere else).
    for (final start in [
      const _Fit(1, 1, Offset.zero, Offset.zero),
      _Fit.boxes(all, model),
    ]) {
      var fit = start;
      for (var round = 0; round < 3; round++) {
        final (pairs, cost) = _pairs(fit);
        if (cost < best) {
          best = cost;
          matches = pairs;
          _fit = fit;
        }
        if (pairs.nonNulls.isEmpty) break;
        fit = _fitTo(pairs);
      }
    }
    _layOver();
  }

  _Fit _fitTo(List<int?> pairs) => _Fit.points(
    [
      for (final (i, j) in pairs.indexed)
        if (j != null) ..._ink[i],
    ],
    [
      for (final j in pairs)
        if (j != null) ..._model[j],
    ],
  );

  /// Lays the ink over the model, by [matches].
  void _layOver() {
    _fit = _fit.withoutOutliers(
      [
        for (final (i, j) in matches.indexed)
          if (j != null) ..._ink[i],
      ],
      [
        for (final j in matches)
          if (j != null) ..._model[j],
      ],
    );
    for (final (i, j) in matches.indexed) {
      if (j != null) _written[j] = [for (final p in _ink[i]) _fit.move(p)];
    }
  }

  (List<int?>, double) _pairs(_Fit fit) {
    final moved = [
      for (final stroke in _ink) [for (final p in stroke) fit.move(p)],
    ];
    final size = max(_ink.length, _model.length);
    final costs = [
      for (var i = 0; i < size; i++)
        [
          for (var j = 0; j < size; j++)
            if (i < _ink.length && j < _model.length)
              min(
                    _unlike,
                    min(
                      _apart(moved[i], _model[j]),
                      _apart(moved[i].reversed.toList(), _model[j]),
                    ),
                  ) +
                  // Equally good: the usual order.
                  0.02 * (i - j).abs() / size
            else
              _unlike,
        ],
    ];
    final found = assign(costs);
    var cost = 0.0;
    final pairs = <int?>[];
    for (var i = 0; i < size; i++) {
      cost += costs[i][found[i]];
      if (i < _ink.length) {
        pairs.add(
          found[i] < _model.length && costs[i][found[i]] < _unlike
              ? found[i]
              : null,
        );
      }
    }
    return (pairs, cost);
  }

  // ---- the mistakes ----

  void _countAndOrder() {
    final missing = {
      for (var j = 0; j < _model.length; j++)
        if (!_written.containsKey(j)) j,
    };
    if (missing.isNotEmpty) {
      final which = missing.length == 1
          ? 'Stroke ${missing.single + 1} is missing'
          : 'Strokes ${_list(missing)} are missing';
      tips.add(
        StrokeTip(
          TipKind.missing,
          // On paper, two strokes in one line look the same as one too few.
          '$which${_onPaper ? ' or joined with another one' : ''}. '
          'Lift the pen after every stroke.',
          missing,
        ),
      );
    }
    final extra = {
      for (final (i, j) in matches.indexed)
        if (j == null) i,
    };
    // On paper a stroke that is missing and one too many are the same one.
    if (extra.isNotEmpty &&
        (_onPaper ? missing.isEmpty : _ink.length > _model.length)) {
      tips.add(
        StrokeTip(
          TipKind.extra,
          extra.length == 1
              ? 'One stroke does not belong to the character.'
              : '${extra.length} strokes do not belong to the character.',
          extra,
        ),
      );
    }

    if (_onPaper) return;
    final order = matches.nonNulls.toList();
    for (var k = 1; k < order.length; k++) {
      final late = order.skip(k).reduce(min);
      if (late < order[k - 1]) {
        tips.add(
          StrokeTip(
            TipKind.order,
            'Order: write stroke ${late + 1} before stroke ${order[k - 1] + 1}.',
            {late, order[k - 1]},
          ),
        );
        break; // the next ones are often only the result of this one
      }
    }

    for (final MapEntry(key: j, value: stroke) in _sorted) {
      final model = _model[j];
      final length = (model.last - model.first).distance;
      final backward = _apart(stroke.reversed.toList(), model);
      if (backward + 0.25 * length < _apart(stroke, model)) {
        tips.add(
          StrokeTip(
            TipKind.direction,
            'Stroke ${j + 1} goes the other way: start ${_start(model)}.',
            {j},
          ),
        );
      }
    }
  }

  /// Every part is laid over its model alone. That tells its size, and the sizes
  /// of the parts are compared with each other: then a wide gap does not look
  /// like narrow parts, and one long stroke not like a big part.
  void _parts() {
    final groups = character.groups;
    if (groups.length < 2 ||
        !groups.every((g) => g.strokes.every(_written.containsKey))) {
      return;
    }
    final fits = [for (final g in groups) _partFit(g)];
    final model = [
      for (final g in groups) _box([for (final j in g.strokes) ..._model[j]]),
    ];
    final found = <StrokeTip>[];
    // Written sizes, compared with the model; null: too thin to say.
    final wide = [
      for (final (k, box) in model.indexed)
        box.width < 0.12 ? null : 1 / fits[k].x,
    ];
    final tall = [
      for (final (k, box) in model.indexed)
        box.height < 0.12 ? null : 1 / fits[k].y,
    ];
    for (final (sizes, usual, more, less) in [
      (wide, 1 / _fit.x, 'wide', 'narrow'),
      (tall, 1 / _fit.y, 'tall', 'flat'),
    ]) {
      for (final (k, size) in sizes.indexed) {
        final others = [
          for (final (n, other) in sizes.indexed)
            if (n != k && other != null) other,
        ];
        if (size == null || others.isEmpty) continue;
        final next = _average(others);
        // Of two parts, the one that is farther from the usual size is named.
        if (log(size / usual).abs() < log(next / usual).abs()) continue;
        found.add(
          StrokeTip(
            TipKind.part,
            '${_big(groups[k].name)} is too ${size > next ? more : less}'
            '${groups.length == 2 ? ' next to ${groups[1 - k].name}' : ''}.',
            groups[k].strokes.toSet(),
            size: log(size / next).abs() / log(limits.partSize),
          ),
        );
      }
    }

    final (x, y) = (
      _average([...wide.nonNulls, if (wide.nonNulls.isEmpty) 1 / _fit.x]),
      _average([...tall.nonNulls, if (tall.nonNulls.isEmpty) 1 / _fit.y]),
    );
    _partSizes = (x, y);
    for (var k = 1; k < groups.length; k++) {
      final (a, b) = (groups[k - 1], groups[k]);
      if (b.place == 'inner') continue; // one part is around the other
      final (before, after) = (fits[k - 1], fits[k]);
      final beside = a.place == 'left' || b.place == 'right';
      final more = beside
          ? (after.back(model[k].topLeft).dx -
                        before.back(model[k - 1].bottomRight).dx) /
                    x -
                (model[k].left - model[k - 1].right)
          : (after.back(model[k].topLeft).dy -
                        before.back(model[k - 1].bottomRight).dy) /
                    y -
                (model[k].top - model[k - 1].bottom);
      found.add(
        StrokeTip(
          TipKind.part,
          '${_big(a.name)} and ${b.name} are too '
          '${more > 0 ? 'far apart' : 'close together'}.',
          {...a.strokes, ...b.strokes},
          size: more.abs() / limits.gap,
        ),
      );
    }
    found
      ..removeWhere((tip) => tip.size <= 1)
      ..sort((a, b) => b.size.compareTo(a.size));
    tips.addAll(found.take(2));
    if (found.isEmpty) return;
    // A wrong part moves all its strokes: look at them inside of their part.
    for (final (k, group) in groups.indexed) {
      if (group.strokes.length < 3) continue;
      for (final j in group.strokes) {
        _written[j] = [
          for (final p in _ink[matches.indexOf(j)]) fits[k].move(p),
        ];
      }
    }
  }

  _Fit _partFit(StrokeGroup group) {
    final ink = [for (final j in group.strokes) ..._ink[matches.indexOf(j)]];
    final model = [for (final j in group.strokes) ..._model[j]];
    final fit = _Fit.points(ink, model);
    return group.strokes.length < 3 ? fit : fit.withoutOutliers(ink, model);
  }

  /// How much wider and taller than the model the character is written.
  late (double, double) _partSizes = (1 / _fit.x, 1 / _fit.y);

  void _strokes() {
    // A stroke of a small part (without an own fit) moves with its part.
    final known = {
      for (final tip in tips)
        if (tip.kind == TipKind.direction) ...tip.strokes,
      if (tips.any((tip) => tip.kind == TipKind.part))
        for (final group in character.groups)
          if (group.strokes.length < 3) ...group.strokes,
    };
    final found = <StrokeTip>[];
    for (final MapEntry(key: j, value: stroke) in _sorted) {
      if (known.contains(j)) continue;
      final model = _model[j];
      void add(String text, double size) {
        if (size > 1) {
          found.add(
            StrokeTip(TipKind.stroke, 'Stroke ${j + 1} $text.', {
              j,
            }, size: size),
          );
        }
      }

      final (is_, should) = (_length(stroke), _length(model));
      if ((is_ - should).abs() > 0.1) {
        add(
          is_ > should ? 'is too long' : 'is too short',
          log(is_ / should).abs() / log(limits.length),
        );
      }
      final shift = _middle(stroke) - _middle(model);
      add(
        shift.dx.abs() > shift.dy.abs()
            ? 'is too far ${shift.dx > 0 ? 'right' : 'left'}'
            : 'is too ${shift.dy > 0 ? 'low' : 'high'}',
        shift.distance / limits.shift,
      );
      final (a, b) = (stroke.last - stroke.first, model.last - model.first);
      // Only straight strokes that are long enough have a clear slant.
      if (b.distance > 0.2 && b.distance > 0.9 * should && a.distance > 0.1) {
        var turn = (a.direction - b.direction) * 180 / pi;
        turn = (turn + 540) % 360 - 180;
        add('has the wrong slant', turn.abs() / limits.slant);
      }
    }
    found.sort((a, b) => b.size.compareTo(a.size));
    final seen = <int>{};
    tips.addAll(found.where((tip) => seen.add(tip.strokes.single)));
  }

  void _whole() {
    final all = {for (var j = 0; j < _model.length; j++) j};
    final (width, height) = _partSizes;
    if (sqrt(width * height) < 0.6) {
      tips.add(StrokeTip(TipKind.whole, 'Write bigger: fill the square.', all));
      return;
    }
    final box = _box([for (final stroke in _model) ...stroke]);
    if (box.shortestSide > 0.3) {
      final shape = width / height;
      if (shape > 1.45 || shape < 1 / 1.45) {
        tips.add(
          StrokeTip(
            TipKind.whole,
            'The whole character is too ${shape > 1 ? 'wide' : 'narrow'}.',
            all,
          ),
        );
      }
    }
    final off = _fit.from - _fit.to;
    if (off.distance > 0.15) {
      final where = off.dx.abs() > off.dy.abs()
          ? 'far ${off.dx > 0 ? 'right' : 'left'}'
          : (off.dy > 0 ? 'low' : 'high');
      tips.add(
        StrokeTip(TipKind.whole, 'The whole character is too $where.', all),
      );
    }
  }

  // ---- small helpers ----

  List<MapEntry<int, List<Offset>>> get _sorted =>
      _written.entries.toList()..sort((a, b) => a.key.compareTo(b.key));

  /// The average of sizes: 2 and 1/2 give 1.
  static double _average(List<double> sizes) =>
      exp(sizes.map(log).reduce((a, b) => a + b) / sizes.length);

  static String _big(String text) => text[0].toUpperCase() + text.substring(1);

  static String _list(Set<int> strokes) {
    final numbers = [for (final j in strokes) '${j + 1}'];
    return '${numbers.take(numbers.length - 1).join(', ')} and ${numbers.last}';
  }

  /// Where a stroke begins, e.g. "at the left".
  static String _start(List<Offset> model) {
    final way = model.last - model.first;
    if (way.dx.abs() > way.dy.abs()) {
      return way.dx > 0 ? 'at the left' : 'at the right';
    }
    return way.dy > 0 ? 'at the top' : 'at the bottom';
  }

  static double _apart(List<Offset> a, List<Offset> b) {
    var sum = 0.0;
    for (var i = 0; i < _points; i++) {
      sum += (a[i] - b[i]).distance;
    }
    return sum / _points;
  }

  static double _length(List<Offset> stroke) {
    var sum = 0.0;
    for (var i = 1; i < stroke.length; i++) {
      sum += (stroke[i] - stroke[i - 1]).distance;
    }
    return sum;
  }

  static Offset _middle(List<Offset> points) =>
      points.reduce((a, b) => a + b) / points.length.toDouble();

  static Rect _box(List<Offset> points) => Rect.fromLTRB(
    points.map((p) => p.dx).reduce(min),
    points.map((p) => p.dy).reduce(min),
    points.map((p) => p.dx).reduce(max),
    points.map((p) => p.dy).reduce(max),
  );

  /// The same line with [_points] points at equal distances: a slow pen leaves
  /// many points and a fast one few.
  static List<Offset> _evenly(List<Offset> line) {
    final step = _length(line) / (_points - 1);
    final result = [line.first];
    var (before, i, done) = (line.first, 1, 0.0);
    while (result.length < _points - 1 && i < line.length && step > 0) {
      final piece = (line[i] - before).distance;
      if (done + piece >= step) {
        before = Offset.lerp(before, line[i], (step - done) / piece)!;
        result.add(before);
        done = 0;
      } else {
        done += piece;
        before = line[i++];
      }
    }
    while (result.length < _points) {
      result.add(line.last);
    }
    return result;
  }
}

/// Moves and stretches the ink over the model.
class _Fit {
  const _Fit(this.x, this.y, this.from, this.to);

  final double x, y; // how much wider and taller it gets
  final Offset from, to; // the middle of the ink and of the model

  Offset move(Offset p) => (p - from).scale(x, y) + to;
  Offset back(Offset p) => (p - to).scale(1 / x, 1 / y) + from;

  /// By the middle and the spread of the points.
  factory _Fit.points(List<Offset> ink, List<Offset> model) {
    final (from, to) = (StrokeCheck._middle(ink), StrokeCheck._middle(model));
    Offset spread(List<Offset> points, Offset middle) {
      var (x, y) = (0.0, 0.0);
      for (final p in points) {
        x += pow(p.dx - middle.dx, 2);
        y += pow(p.dy - middle.dy, 2);
      }
      return Offset(sqrt(x / points.length), sqrt(y / points.length));
    }

    return _Fit._sizes(spread(ink, from), spread(model, to), 0.06, from, to);
  }

  /// Moves closer to the strokes that fit well: one stroke that is much too long
  /// must not make all others look too short. (Least squares again and again, in
  /// which a point counts less the farther it is away.)
  _Fit withoutOutliers(List<Offset> ink, List<Offset> model) {
    var fit = this;
    for (var round = 0; round < 15 && ink.isNotEmpty; round++) {
      final weights = [
        for (final (i, p) in ink.indexed)
          1 / (0.02 + (fit.move(p) - model[i]).distance),
      ];
      final sum = weights.reduce((a, b) => a + b);
      var (from, to) = (Offset.zero, Offset.zero);
      for (final (i, w) in weights.indexed) {
        from += ink[i] * (w / sum);
        to += model[i] * (w / sum);
      }
      var (both, inkOnly) = (Offset.zero, Offset.zero);
      for (final (i, w) in weights.indexed) {
        final (a, b) = (ink[i] - from, model[i] - to);
        both += Offset(a.dx * b.dx, a.dy * b.dy) * (w / sum);
        inkOnly += Offset(a.dx * a.dx, a.dy * a.dy) * (w / sum);
      }
      // Too flat or too narrow to say anything: as before.
      final x = inkOnly.dx * fit.x * fit.x > 0.0036
          ? both.dx / inkOnly.dx
          : fit.x;
      final y = inkOnly.dy * fit.y * fit.y > 0.0036
          ? both.dy / inkOnly.dy
          : fit.y;
      fit = _Fit(x.clamp(0.3, 6), y.clamp(0.3, 6), from, to);
    }
    return fit;
  }

  factory _Fit.boxes(List<Offset> ink, List<Offset> model) {
    final (a, b) = (StrokeCheck._box(ink), StrokeCheck._box(model));
    return _Fit._sizes(
      a.bottomRight - a.topLeft,
      b.bottomRight - b.topLeft,
      0.2,
      a.center,
      b.center,
    );
  }

  /// A character like 一 has no height, so its width decides alone.
  factory _Fit._sizes(
    Offset ink,
    Offset model,
    double flat,
    Offset from,
    Offset to,
  ) {
    var x = model.dx / max(ink.dx, 1e-3);
    var y = model.dy / max(ink.dy, 1e-3);
    if (model.dx < flat) x = y;
    if (model.dy < flat) y = x;
    if (model.dx < flat && model.dy < flat) x = y = 1;
    return _Fit(x.clamp(0.3, 6), y.clamp(0.3, 6), from, to);
  }
}

/// The cheapest way to give every row its own column (the Hungarian method). The
/// table is square. Returns the column of every row.
List<int> assign(List<List<double>> costs) {
  final n = costs.length;
  final rows = List.filled(n + 1, 0.0), columns = List.filled(n + 1, 0.0);
  final rowOf = List.filled(n + 1, 0);
  for (var row = 1; row <= n; row++) {
    rowOf[0] = row;
    final least = List.filled(n + 1, double.infinity);
    final used = List.filled(n + 1, false);
    final way = List.filled(n + 1, 0);
    var column = 0;
    while (rowOf[column] != 0) {
      used[column] = true;
      final r = rowOf[column];
      var (delta, next) = (double.infinity, 0);
      for (var c = 1; c <= n; c++) {
        if (used[c]) continue;
        final cost = costs[r - 1][c - 1] - rows[r] - columns[c];
        if (cost < least[c]) {
          least[c] = cost;
          way[c] = column;
        }
        if (least[c] < delta) (delta, next) = (least[c], c);
      }
      for (var c = 0; c <= n; c++) {
        if (used[c]) {
          rows[rowOf[c]] += delta;
          columns[c] -= delta;
        } else {
          least[c] -= delta;
        }
      }
      column = next;
    }
    while (column != 0) {
      rowOf[column] = rowOf[way[column]];
      column = way[column];
    }
  }
  final result = List.filled(n, 0);
  for (var c = 1; c <= n; c++) {
    result[rowOf[c] - 1] = c - 1;
  }
  return result;
}
