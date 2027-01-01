import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../services/lips.dart';
import '../state/app_state.dart';
import 'theme.dart';
import 'widgets.dart';

/// What the front camera sees of the lips, as a drawing.
class LipMirror extends StatefulWidget {
  const LipMirror({super.key, required this.onLips});

  final void Function(Lips lips) onLips;

  @override
  State<LipMirror> createState() => _LipMirrorState();
}

class _LipMirrorState extends State<LipMirror> {
  StreamSubscription<Lips?>? _camera;
  Lips? _lips;
  bool _started = false;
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
        .lipCamera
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

  void _look(Lips? lips) {
    if (lips != null) widget.onLips(lips);
    setState(() {
      _started = true;
      _lips = lips;
    });
  }

  void _fail(Object error) {
    _camera?.cancel();
    if (!mounted) return;
    setState(() {
      _started = false;
      _error = cameraProblem(error, use: 'The lip check', model: 'face model');
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_error case final error?) {
      return MessageCard(
        icon: Icons.videocam_off_outlined,
        title: 'No lips to see',
        text: error,
        button: 'Try again',
        onPressed: () => setState(_start),
      );
    }
    final lips = _lips;
    return PaperCard(
      child: Column(
        children: [
          SizedBox(
            height: 120,
            width: double.infinity,
            child: lips == null
                ? const Icon(
                    Icons.face_outlined,
                    size: 56,
                    color: HanziColors.muted,
                  )
                : CustomPaint(painter: LipPainter(lips)),
          ),
          Text(
            switch ((_download, _started, lips)) {
              (final part?, _, _) =>
                'Getting the face model, only this once: '
                    '${(part * 100).floor()}% of 4 MB',
              (_, false, _) => 'Starting the camera…',
              (_, _, null) =>
                'Look at the front camera, so that it sees your face.',
              _ =>
                'Look at the front camera while you speak, not at the screen.',
            },
            textAlign: TextAlign.center,
            style: const TextStyle(color: HanziColors.muted),
          ),
        ],
      ),
    );
  }
}

/// The lips as a shape, in the middle of its space.
class LipPainter extends CustomPainter {
  LipPainter(this.lips);

  final Lips lips;

  @override
  void paint(Canvas canvas, Size size) {
    // A wide open mouth is about as high as 0.7 of the distance of the eyes.
    final scale = size.height / 0.75 < size.width / 0.85
        ? size.height / 0.75
        : size.width / 0.85;
    final middle = size.center(Offset(0, -0.03 * scale));
    Path edge(List<Offset> points) =>
        Path()..addPolygon([for (final p in points) middle + p * scale], true);
    final inner = edge(lips.inner);
    canvas
      ..drawPath(edge(lips.outer), Paint()..color = HanziColors.action)
      ..drawPath(inner, Paint()..color = HanziColors.ink)
      ..drawPath(
        inner,
        Paint()
          ..color = HanziColors.redSoft
          ..style = PaintingStyle.stroke
          ..strokeWidth = size.height * 0.012,
      );
  }

  @override
  bool shouldRepaint(LipPainter old) => old.lips != lips;
}
