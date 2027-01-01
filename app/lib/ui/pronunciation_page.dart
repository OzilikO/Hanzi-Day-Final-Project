import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/results.dart';
import '../models/word.dart';
import '../state/app_state.dart';
import 'theme.dart';
import 'widgets.dart';

enum _Step { ready, recording, checking }

/// Say the word and get feedback for every syllable.
class PronunciationPage extends StatefulWidget {
  const PronunciationPage({super.key, required this.word});

  final SavedWord word;

  @override
  State<PronunciationPage> createState() => _PronunciationPageState();
}

class _PronunciationPageState extends State<PronunciationPage> {
  static const _maxLength = Duration(seconds: 6);

  late final AppState _state = context.read<AppState>();
  _Step _step = _Step.ready;
  PronunciationResult? _result;
  Timer? _limit;

  @override
  void dispose() {
    _limit?.cancel();
    if (_step == _Step.recording) unawaited(_state.voice.stopRecording());
    super.dispose();
  }

  Future<void> _start() async {
    if (!await _state.voice.startRecording()) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Allow the microphone in the phone settings.'),
        ),
      );
      return;
    }
    if (!mounted) {
      await _state.voice.stopRecording();
      return;
    }
    setState(() {
      _step = _Step.recording;
      _result = null;
    });
    _limit = Timer(_maxLength, _stop);
  }

  Future<void> _stop() async {
    if (_step != _Step.recording) return;
    _limit?.cancel();
    setState(() => _step = _Step.checking);
    final wav = await _state.voice.stopRecording();
    if (!mounted) return;
    if (wav != null) {
      await tryOrTell(context, () async {
        final result = await _state.ai.checkPronunciation(widget.word.han, wav);
        if (mounted) setState(() => _result = result);
        await _state.cloud.savePractice(
          widget.word.id,
          kind: 'pronunciation',
          score: result.score,
          details: [for (final s in result.syllables) s.toJson()],
        );
        await _state.refresh();
      });
    }
    if (mounted) setState(() => _step = _Step.ready);
  }

  @override
  Widget build(BuildContext context) {
    final result = _result;
    return Scaffold(
      appBar: AppBar(title: const Text('Say it')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            PaperCard(
              padding: const EdgeInsets.symmetric(vertical: 22, horizontal: 16),
              child: WordHeadline(
                han: widget.word.han,
                pinyin: widget.word.pinyin,
                english: widget.word.english,
              ),
            ),
            const SizedBox(height: 12),
            SpeakButton(widget.word.han, label: 'Listen first'),
            const SizedBox(height: 24),
            Center(
              child: SizedBox.square(
                dimension: 84,
                child: IconButton.filled(
                  onPressed: switch (_step) {
                    _Step.ready => _start,
                    _Step.recording => _stop,
                    _Step.checking => null,
                  },
                  iconSize: 38,
                  tooltip: _step == _Step.recording ? 'Stop' : 'Record',
                  icon: _step == _Step.checking
                      ? const CircularProgressIndicator()
                      : Icon(_step == _Step.recording ? Icons.stop : Icons.mic),
                ),
              ),
            ),
            const SizedBox(height: 10),
            Text(
              switch (_step) {
                _Step.ready => result == null ? 'Tap and speak' : 'Try again',
                _Step.recording => 'Listening… tap to stop',
                _Step.checking => 'Checking…',
              },
              textAlign: TextAlign.center,
              style: const TextStyle(color: HanziColors.muted),
            ),
            if (result != null) ...[
              const SizedBox(height: 16),
              PaperCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Overline('Your score'),
                    Text(
                      '${result.score}/100',
                      style: const TextStyle(
                        fontSize: 32,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    for (final s in result.syllables)
                      FeedbackBox(
                        status: s.status,
                        title: s.pinyin,
                        text: s.feedback,
                      ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
