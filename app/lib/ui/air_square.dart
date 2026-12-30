import 'dart:async';
import 'dart:math';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../services/air_pen.dart';
import '../services/hands.dart';
import '../state/app_state.dart';
import 'strokes.dart';
import 'theme.dart';
import 'widgets.dart';

/// Writing in the air: what the front camera sees, drawn as hands of points
/// and lines, with the practice square in it.
class AirSquare extends StatefulWidget {
  const AirSquare({
    super.key,
    required this.paper,
    required this.writing,
    required this.onPoint,
  });

  final StrokePainter paper;
  final bool writing; // false: the character is being checked

  /// A new point of the pen, from (0, 0) to (1, 1) in the square.
  final void Function(Offset point, {required bool newStroke}) onPoint;

  @override
  State<AirSquare> createState() => _AirSquareState();
}

class _AirSquareState extends State<AirSquare> {
  StreamSubscription<HandsPicture>? _camera;
  AirPen _pen = AirPen();
  bool _started = false; // the first picture arrived
  bool _drawing = false;
  double? _download;
  String? _error;

  @override
  void initState() {
    super.initState();
    _start();
  }

  void _start() {
    _error = null;
    _camera = context
        .read<AppState>()
        .handCamera
        .watch(
          onDownload: (part) {
            if (mounted) setState(() => _download = part < 1 ? part : null);
          },
        )
        .listen(_look, onError: _fail);
  }

  @override
  void dispose() {
    _camera?.cancel();
    super.dispose();
  }

  void _fail(Object error) {
    _camera?.cancel();
    if (!mounted) return;
    setState(() {
      _started = false;
      _error = switch (error) {
        PlatformException(code: 'camera_denied') =>
          'Writing in the air needs the camera. Allow it for HanziDay in the '
              'phone’s settings. Pictures are not stored or sent.',
        PlatformException() => 'The camera could not be opened.',
        _ =>
          'The hand model is not ready. It is downloaded the first time, so '
              'check the internet connection.',
      };
    });
  }

  /// The square on the picture, in parts of its width and height. It is on the
  /// side of the writing hand, so the other hand has room beside or below it.
  static const _width = 0.66;
  Rect get _square => Rect.fromLTWH(
    _pen.rightHanded ? 1 - _width - 0.03 : 0.03,
    0.04,
    _width,
    _width * _AirPainter.shape,
  );

  void _look(HandsPicture picture) {
    final move = _pen.update(picture);
    final tip = _pen.tip;
    var newStroke = false;
    if (!_pen.down) _drawing = false;
    if (move != PenMove.none && widget.writing) {
      final point = Offset(
        (tip!.dx - _square.left) / _square.width,
        (tip.dy - _square.top) / _square.height,
      );
      // A stroke starts in the square, but may go a little over its edge.
      final inside = const Rect.fromLTWH(0, 0, 1, 1).inflate(0.03);
      if (move == PenMove.start) _drawing = false;
      if (_drawing || inside.contains(point)) {
        newStroke = !_drawing;
        _drawing = true;
        widget.onPoint(point, newStroke: newStroke);
      }
    }
    if (newStroke) HapticFeedback.selectionClick();
    setState(() => _started = true);
  }

  String get _help {
    if (_download case final part?) {
      return 'Getting the hand model, only this once: '
          '${(part * 100).floor()}% of 8 MB';
    }
    if (!_started) return 'Starting the camera…';
    if (!widget.writing) return '';
    final (write, press) = _pen.rightHanded
        ? ('right', 'left')
        : ('left', 'right');
    if (_pen.writer == null && _pen.button == null) {
      return 'Stand the phone up and show both hands.';
    }
    if (_pen.button == null) return 'Now also show your $press hand.';
    if (_pen.writer == null) return 'Point with your $write index finger.';
    return _pen.down
        ? 'Writing. Open your $press hand to lift the pen.'
        : 'Point where the stroke starts, then close your $press hand.';
  }

  @override
  Widget build(BuildContext context) {
    if (_error case final error?) {
      return MessageCard(
        icon: Icons.videocam_off_outlined,
        title: 'No hands to see',
        text: error,
        button: 'Try again',
        onPressed: () => setState(_start),
      );
    }
    // Not higher than about half of the screen: the buttons below must be in
    // reach, because nobody can scroll while writing with both hands.
    final height = MediaQuery.sizeOf(context).height * 0.52;
    return Column(
      children: [
        ConstrainedBox(
          constraints: BoxConstraints(maxHeight: height),
          child: AspectRatio(
            aspectRatio: _AirPainter.shape,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: CustomPaint(
                painter: _AirPainter(
                  pen: _pen,
                  square: _square,
                  paper: widget.paper,
                ),
                child: const SizedBox.expand(),
              ),
            ),
          ),
        ),
        const SizedBox(height: 4),
        // Always equally high, so the page does not jump.
        SizedBox(
          height: 48,
          child: Row(
            children: [
              Expanded(child: Text(_help, maxLines: 2)),
              IconButton(
                tooltip: _pen.rightHanded
                    ? 'Write with the left hand'
                    : 'Write with the right hand',
                onPressed: _drawing
                    ? null
                    : () => setState(
                        () => _pen = AirPen(rightHanded: !_pen.rightHanded),
                      ),
                icon: const Icon(Icons.swap_horiz),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _AirPainter extends CustomPainter {
  _AirPainter({required this.pen, required this.square, required this.paper});

  /// Width by height of the camera picture (480 x 640).
  static const shape = 3 / 4;

  /// Which of the 21 points belong together.
  static const _fingers = [
    [0, 1, 2, 3, 4],
    [0, 5, 6, 7, 8],
    [5, 9, 10, 11, 12],
    [9, 13, 14, 15, 16],
    [13, 17, 18, 19, 20],
    [0, 17],
  ];

  final AirPen pen;
  final Rect square;
  final StrokePainter paper;

  @override
  void paint(Canvas canvas, Size size) {
    Offset at(Offset p) => Offset(p.dx * size.width, p.dy * size.height);
    canvas.drawRect(Offset.zero & size, Paint()..color = HanziColors.line);

    final sheet = Rect.fromPoints(at(square.topLeft), at(square.bottomRight));
    canvas
      ..drawRRect(
        RRect.fromRectAndRadius(sheet, const Radius.circular(12)),
        Paint()..color = HanziColors.card,
      )
      ..save()
      ..translate(sheet.left, sheet.top);
    paper.paint(canvas, sheet.size);
    canvas.restore();

    final width = max(2.0, size.width * 0.008);
    void hand(Hand hand, Color color) {
      final line = Paint()
        ..color = color.withValues(alpha: 0.55)
        ..style = PaintingStyle.stroke
        ..strokeWidth = width
        ..strokeCap = StrokeCap.round;
      for (final finger in _fingers) {
        canvas.drawPath(
          Path()
            ..addPolygon([for (final i in finger) at(hand.points[i])], false),
          line,
        );
      }
      for (final point in hand.points) {
        canvas.drawCircle(at(point), width, Paint()..color = color);
      }
    }

    if (pen.writer case final writer?) hand(writer, HanziColors.muted);
    if (pen.button case final button?) {
      hand(button, pen.down ? HanziColors.seal : HanziColors.jade);
    }
    if (pen.tip case final tip?) {
      canvas.drawCircle(
        at(tip),
        size.width * 0.022,
        Paint()
          ..color = pen.down ? HanziColors.seal : HanziColors.jade
          ..style = pen.down ? PaintingStyle.fill : PaintingStyle.stroke
          ..strokeWidth = width,
      );
    }
  }

  /// The pen changes with every picture.
  @override
  bool shouldRepaint(_AirPainter oldDelegate) => true;
}
