import 'dart:io';
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

/// The microphone and the loudspeaker. An interface, so tests need neither.
abstract class Voice {
  /// False when the learner did not allow the microphone.
  Future<bool> startRecording();

  /// The recording as a 16 kHz mono WAV file, the format of the AI server.
  Future<Uint8List?> stopRecording();

  Future<void> play(Uint8List wav);
}

class PhoneVoice implements Voice {
  final _recorder = AudioRecorder();
  final _player = AudioPlayer();

  @override
  Future<bool> startRecording() async {
    if (!await _recorder.hasPermission()) return false;
    await _player.stop(); // or the example would be in the recording
    final folder = await getTemporaryDirectory();
    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: '${folder.path}/recording.wav',
    );
    return true;
  }

  @override
  Future<Uint8List?> stopRecording() async {
    final path = await _recorder.stop();
    if (path == null) return null;
    final file = File(path);
    final bytes = await file.readAsBytes();
    await file.delete(); // the voice stays on the phone no longer than needed
    return bytes;
  }

  @override
  Future<void> play(Uint8List wav) async {
    await _player.stop();
    await _player.play(BytesSource(wav, mimeType: 'audio/wav'));
  }
}
