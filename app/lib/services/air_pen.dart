import 'dart:math';
import 'dart:ui';

import 'hands.dart';

/// What the pen in the air does with a new picture.
enum PenMove { none, start, draw }

/// Writing with two hands in front of the camera: the index finger of one hand
/// is the pen; the other hand is the button. Closed: the pen is down. Open: up.
class AirPen {
  AirPen({this.rightHanded = true});

  /// The hand that writes. In a mirror it is on the same side.
  final bool rightHanded;

  /// After this long (ms) without seeing a hand it counts as gone. Shorter gaps
  /// happen while a hand moves fast.
  static const _gone = 350;

  /// The closed button hand may be gone for longer: seen from the side, the model
  /// often loses it. The open hand, which lifts the pen, it finds from everywhere.
  static const _closedGone = 1500;

  /// So many pictures in a row must agree before the button changes.
  static const _sure = 2;

  Hand? writer;
  Hand? button;

  /// The tip of the pen, without the trembling. Null: no writing hand.
  Offset? tip;
  bool down = false;

  int _writerSeen = -_gone, _buttonSeen = -_gone;
  int _votes = 0;
  bool _drawing = false;
  final _x = SmoothValue(), _y = SmoothValue();

  PenMove update(HandsPicture picture) {
    _whoIsWho(picture);
    final t = picture.t;

    final button = this.button;
    if (button != null && _buttonSeen == t) {
      final closed = button.closed;
      _votes = closed != null && closed != down ? _votes + 1 : 0;
      if (_votes >= _sure) {
        down = !down;
        _votes = 0;
      }
    } else if (button == null) {
      down = false;
      _votes = 0;
    }

    final writer = this.writer;
    if (writer == null) {
      tip = null;
      _x.reset();
      _y.reset();
    } else if (_writerSeen == t) {
      final raw = writer.points[Hand.indexTip];
      tip = Offset(_x.next(raw.dx, t), _y.next(raw.dy, t));
    }

    if (!down || tip == null) {
      _drawing = false;
      return PenMove.none;
    }
    if (_writerSeen != t) return PenMove.none; // a short gap in the stroke
    final move = _drawing ? PenMove.draw : PenMove.start;
    _drawing = true;
    return move;
  }

  /// Follows the hands from picture to picture. Only a hand that just appeared
  /// gets its role from the side it is on.
  void _whoIsWho(HandsPicture picture) {
    final t = picture.t;
    if (t - _writerSeen > _gone) writer = null;
    if (t - _buttonSeen > (down ? _closedGone : _gone)) button = null;

    final hands = [...picture.hands];
    // Sometimes the same hand is found twice.
    if (hands.length == 2 && _distance(hands[0], hands[1]) < 0.08) {
      hands.removeLast();
    }
    if (hands.isEmpty) return;

    double asWriter(Hand hand) => writer != null
        ? _distance(hand, writer!)
        : _side(hand, right: rightHanded);
    double asButton(Hand hand) => button != null
        ? _distance(hand, button!)
        : _side(hand, right: !rightHanded);

    if (hands.length == 1) {
      final hand = hands.single;
      asWriter(hand) <= asButton(hand) ? _write(hand, t) : _press(hand, t);
      return;
    }
    final [a, b] = hands;
    if (asWriter(a) + asButton(b) <= asWriter(b) + asButton(a)) {
      _write(a, t);
      _press(b, t);
    } else {
      _write(b, t);
      _press(a, t);
    }
  }

  void _write(Hand hand, int t) {
    writer = hand;
    _writerSeen = t;
  }

  void _press(Hand hand, int t) {
    button = hand;
    _buttonSeen = t;
  }

  static double _distance(Hand a, Hand b) =>
      (a.points[Hand.wrist] - b.points[Hand.wrist]).distance;

  /// How far a hand is from the edge on its side.
  static double _side(Hand hand, {required bool right}) {
    final x = hand.points[Hand.wrist].dx;
    return right ? 1 - x : x;
  }
}

/// The 1 euro filter (Casiez, Roussel, Vogel, 2012): smooths a slow movement a
/// lot, so a line does not tremble, and a fast one little, so it does not lag.
class SmoothValue {
  SmoothValue({this.calm = 1.5, this.speed = 6});

  final double calm; // lower: less trembling
  final double speed; // higher: less delay when moving fast

  double? _value;
  double _slope = 0;
  int _t = 0;

  void reset() {
    _value = null;
    _slope = 0;
  }

  double next(double raw, int t) {
    final before = _value;
    final seconds = max(t - _t, 1) / 1000;
    _t = t;
    if (before == null) return _value = raw;
    _slope += _part(1, seconds) * ((raw - before) / seconds - _slope);
    final part = _part(calm + speed * _slope.abs(), seconds);
    return _value = before + part * (raw - before);
  }

  static double _part(double cutoff, double seconds) =>
      1 / (1 + 1 / (2 * pi * cutoff * seconds));
}
