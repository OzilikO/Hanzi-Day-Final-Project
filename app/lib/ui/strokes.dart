import 'package:material_ui/material_ui.dart';

import '../models/lesson.dart';
import '../services/handwriting.dart';
import '../services/stroke_check.dart';
import 'theme.dart';

/// The character data uses a 1024 x 1024 box in which y goes up from the
/// baseline at 900; the screen's y goes down.
const double _box = 1024;
const double _baseline = 900;

/// Reads the SVG path of a stroke outline. The data uses only the absolute
/// commands M, L, Q, C and Z.
Path parseOutline(String svg) {
  final path = Path();
  final tokens = svg.trim().split(RegExp(r'[\s,]+'));
  var i = 0;
  double x() => double.parse(tokens[i++]);
  double y() => _baseline - double.parse(tokens[i++]);
  while (i < tokens.length) {
    switch (tokens[i++]) {
      case 'M':
        path.moveTo(x(), y());
      case 'L':
        path.lineTo(x(), y());
      case 'Q':
        path.quadraticBezierTo(x(), y(), x(), y());
      case 'C':
        path.cubicTo(x(), y(), x(), y(), x(), y());
      case 'Z':
        path.close();
      case final other:
        throw FormatException('Unknown path command $other');
    }
  }
  return path;
}

/// The strokes of one character, ready to be drawn.
class StrokeShapes {
  StrokeShapes(CharacterInfo character)
    : outlines = [for (final s in character.strokes) parseOutline(s)],
      medians = [
        for (final median in character.medians)
          Path()..addPolygon([
            for (final (x, y) in median) Offset(x, _baseline - y),
          ], false),
      ];

  final List<Path> outlines;
  final List<Path> medians;

  int get count => outlines.length;
}

/// The practice square: dashed guide lines, the character, and the ink.
class StrokePainter extends CustomPainter {
  StrokePainter({
    this.shapes,
    this.guide = true,
    this.highlight,
    this.ink = const [],
    this.tips = const [],
    this.matches = const [],
    this.onPaper = false,
    super.repaint,
    this.animation,
  });

  final StrokeShapes? shapes;

  /// Writes the character from 0 (nothing) to 1 (all strokes).
  final Animation<double>? animation;

  /// The stroke to write next: colored, with a dot where it starts.
  final int? highlight;

  /// Show the whole character in light gray.
  final bool guide;

  /// What the learner wrote, in units of the square's size.
  final List<List<InkPoint>> ink;

  /// What the stroke check found: these strokes are red, missing ones light red.
  final List<StrokeTip> tips;

  /// The number of every written stroke in the character, shown where it starts.
  final List<int?> matches;

  /// The ink is in a photo below: draw only what the check found.
  final bool onPaper;

  @override
  void paint(Canvas canvas, Size size) {
    if (!onPaper) _guideLines(canvas, size);
    final shapes = this.shapes;
    if (shapes != null) {
      canvas
        ..save()
        ..scale(size.width / _box, size.height / _box);
      if (guide) {
        final gray = Paint()..color = const Color(0xFFDDD5C9);
        for (final outline in shapes.outlines) {
          canvas.drawPath(outline, gray);
        }
      }
      if (highlight case final next? when next < shapes.count) {
        canvas.drawPath(
          shapes.outlines[next],
          Paint()..color = const Color(0xFFF0B5A8),
        );
        final start = shapes.medians[next].computeMetrics().first;
        canvas.drawCircle(
          start.getTangentForOffset(0)!.position,
          26,
          Paint()..color = HanziColors.seal,
        );
      }
      for (final tip in tips) {
        if (tip.kind != TipKind.missing) continue;
        for (final j in tip.strokes) {
          canvas.drawPath(
            shapes.outlines[j],
            Paint()..color = const Color(0xFFF0B5A8),
          );
        }
      }
      final written = (animation?.value ?? 0) * shapes.count;
      for (var i = 0; i < shapes.count && written > i; i++) {
        _stroke(canvas, shapes, i, (written - i).clamp(0, 1).toDouble());
      }
      canvas.restore();
    }
    _ink(canvas, size);
  }

  /// Draw a stroke as if a pen moved along its middle: a thick line that is
  /// cut off at the outline.
  void _stroke(Canvas canvas, StrokeShapes shapes, int i, double part) {
    final ink = Paint()..color = HanziColors.ink;
    if (part >= 1) {
      canvas.drawPath(shapes.outlines[i], ink);
      return;
    }
    final pen = Paint()
      ..color = HanziColors.seal
      ..style = PaintingStyle.stroke
      ..strokeWidth = 200
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    canvas
      ..save()
      ..clipPath(shapes.outlines[i]);
    for (final metric in shapes.medians[i].computeMetrics()) {
      canvas.drawPath(metric.extractPath(0, metric.length * part), pen);
    }
    canvas.restore();
  }

  void _ink(Canvas canvas, Size size) {
    final pen = Paint()
      ..color = HanziColors.ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = size.width * (onPaper ? 0.018 : 0.035)
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final wrong = <int?>{
      for (final tip in tips)
        if (tip.kind != TipKind.whole && tip.kind != TipKind.extra)
          ...tip.strokes,
    };
    final extra = tips.any((tip) => tip.kind == TipKind.extra);
    for (final (i, stroke) in ink.indexed) {
      if (i < matches.length) {
        final red = matches[i] == null ? extra : wrong.contains(matches[i]);
        if (onPaper && !red) continue;
        pen.color = red ? HanziColors.seal : HanziColors.ink;
      }
      final points = [
        for (final p in stroke) Offset(p.x * size.width, p.y * size.height),
      ];
      if (points.length == 1) {
        canvas.drawCircle(points.single, size.width * 0.0175, Paint());
      } else {
        canvas.drawPath(Path()..addPolygon(points, false), pen);
      }
    }
    _numbers(canvas, size);
  }

  void _numbers(Canvas canvas, Size size) {
    for (final (i, j) in matches.indexed) {
      if (j == null || i >= ink.length) continue;
      final text = TextPainter(
        text: TextSpan(
          text: '${j + 1}',
          style: TextStyle(
            color: HanziColors.card,
            fontSize: size.width * 0.038,
            fontWeight: FontWeight.w700,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      final start = ink[i].first;
      final at = Offset(start.x * size.width, start.y * size.height);
      canvas.drawCircle(
        at,
        size.width * 0.028,
        Paint()..color = HanziColors.jade,
      );
      text
        ..paint(canvas, at - text.size.center(Offset.zero))
        ..dispose();
    }
  }

  void _guideLines(Canvas canvas, Size size) {
    final line = Paint()
      ..color = HanziColors.line
      ..strokeWidth = 1;
    void dashed(Offset from, Offset to) {
      const steps = 40;
      for (var i = 0; i < steps; i += 2) {
        canvas.drawLine(
          Offset.lerp(from, to, i / steps)!,
          Offset.lerp(from, to, (i + 1) / steps)!,
          line,
        );
      }
    }

    dashed(Offset.zero, size.bottomRight(Offset.zero));
    dashed(size.topRight(Offset.zero), size.bottomLeft(Offset.zero));
    dashed(size.topCenter(Offset.zero), size.bottomCenter(Offset.zero));
    dashed(size.centerLeft(Offset.zero), size.centerRight(Offset.zero));
  }

  /// The ink list grows while the finger moves, so always draw again.
  @override
  bool shouldRepaint(StrokePainter oldDelegate) => true;
}

/// A character that writes itself, stroke by stroke. Tap to see it again.
class StrokeOrder extends StatefulWidget {
  const StrokeOrder(this.character, {super.key, this.size = 110});

  final CharacterInfo character;
  final double size;

  @override
  State<StrokeOrder> createState() => _StrokeOrderState();
}

class _StrokeOrderState extends State<StrokeOrder>
    with SingleTickerProviderStateMixin {
  late final _shapes = StrokeShapes(widget.character);
  late final _animation = AnimationController(
    vsync: this,
    duration: Duration(milliseconds: 650 * _shapes.count),
  );

  @override
  void initState() {
    super.initState();
    _animation.forward();
  }

  @override
  void dispose() {
    _animation.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Semantics(
    button: true,
    label: 'Show how to write ${widget.character.han}',
    child: GestureDetector(
      onTap: () => _animation.forward(from: 0),
      child: Container(
        width: widget.size,
        height: widget.size,
        decoration: BoxDecoration(
          color: HanziColors.card,
          border: Border.all(color: HanziColors.line),
          borderRadius: BorderRadius.circular(12),
        ),
        child: CustomPaint(
          painter: StrokePainter(
            shapes: _shapes,
            animation: _animation,
            repaint: _animation,
          ),
        ),
      ),
    ),
  );
}
