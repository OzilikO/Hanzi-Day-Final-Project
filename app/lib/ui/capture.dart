import 'dart:async';
import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/word.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'theme.dart';
import 'widgets.dart';
import 'word_page.dart';

/// Ask for a photo (camera or gallery) and open its result.
Future<void> captureWord(BuildContext context) async {
  final source = await showModalBottomSheet<ImageSource>(
    context: context,
    backgroundColor: HanziColors.paper,
    showDragHandle: true,
    builder: (context) => SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          ListTile(
            leading: const Icon(Icons.photo_camera_outlined),
            title: const Text('Take a photo'),
            subtitle: const Text('Put one object in the middle'),
            onTap: () => Navigator.pop(context, ImageSource.camera),
          ),
          ListTile(
            leading: const Icon(Icons.photo_library_outlined),
            title: const Text('Choose from the gallery'),
            onTap: () => Navigator.pop(context, ImageSource.gallery),
          ),
        ],
      ),
    ),
  );
  if (source == null) return;
  final XFile? file;
  try {
    file = await ImagePicker().pickImage(
      source: source,
      maxWidth: 1600,
      maxHeight: 1600,
      imageQuality: 88,
    );
  } on Exception {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('The camera could not be opened.')),
      );
    }
    return;
  }
  if (file == null) return;
  final photo = await file.readAsBytes();
  if (context.mounted) await openPage(context, ResultPage(photo: photo));
}

/// The photo with the word the model found; the learner confirms it,
/// picks another guess or types the word.
class ResultPage extends StatefulWidget {
  const ResultPage({super.key, required this.photo});

  final Uint8List photo;

  @override
  State<ResultPage> createState() => _ResultPageState();
}

class _ResultPageState extends State<ResultPage> {
  List<Guess>? _guesses; // null while the model looks at the photo
  bool _onPhone = false; // who found them: the phone or the AI server
  double? _download; // 0 to 1 while the model is downloaded
  Guess? _chosen;
  String? _error;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _recognize();
  }

  Future<void> _recognize() async {
    setState(() {
      _error = _guesses = null;
      _download = null;
    });
    try {
      final result = await context.read<AppState>().recognize(
        widget.photo,
        onDownload: (part) {
          if (mounted) setState(() => _download = part < 1 ? part : null);
        },
      );
      if (!mounted) return;
      setState(() {
        _guesses = result.guesses;
        _onPhone = result.onPhone;
        _chosen = result.guesses.firstOrNull;
      });
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  Future<void> _edit() async {
    final edited = await showDialog<Guess>(
      context: context,
      builder: (_) => _EditDialog(guess: _chosen),
    );
    if (edited != null) setState(() => _chosen = edited);
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    final state = context.read<AppState>();
    SavedWord? word;
    await tryOrTell(
      context,
      () async => word = await state.saveWord(_chosen!, photo: widget.photo),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (word == null) return;
    // On to the lesson; "back" from there leads home, not to this photo.
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(builder: (_) => WordPage(word: word!, isNew: true)),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Your photo')),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          WholePhoto(MemoryImage(widget.photo), label: 'Your photo'),
          const SizedBox(height: 14),
          ..._content(),
        ],
      ),
    ),
  );

  List<Widget> _content() {
    if (_error case final error?) {
      return [
        MessageCard(
          icon: Icons.cloud_off_outlined,
          title: 'The photo was not analysed',
          text: error,
          button: 'Try again',
          onPressed: _recognize,
        ),
      ];
    }
    final guesses = _guesses;
    if (guesses == null) {
      return [
        Padding(
          padding: const EdgeInsets.all(28),
          child: Center(child: CircularProgressIndicator(value: _download)),
        ),
        Text(switch (_download) {
          null => 'Finding the word…',
          final part =>
            'Getting the photo model, only this once: '
                '${(part * 100).floor()}% of 41 MB',
        }, textAlign: TextAlign.center),
      ];
    }
    final chosen = _chosen;
    if (chosen == null) {
      return [
        MessageCard(
          icon: Icons.search_off,
          title: 'No object found',
          text: 'Go closer and try again, or type the word yourself.',
          button: 'Type the word',
          onPressed: _edit,
        ),
      ];
    }
    return [
      PaperCard(
        child: Column(
          children: [
            WordHeadline(
              han: chosen.han,
              pinyin: chosen.pinyin,
              english: chosen.english,
            ),
            SpeakButton(chosen.han),
            if (chosen.score case final score?)
              Text(
                'The model on ${_onPhone ? 'your phone' : 'the AI server'} is '
                '${(score * 100).round()}% sure. Is this right?',
                textAlign: TextAlign.center,
                style: const TextStyle(color: HanziColors.muted),
              ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: FilledButton(
                    onPressed: _saving ? null : _save,
                    child: Text(_saving ? 'Saving…' : 'Save and learn'),
                  ),
                ),
                const SizedBox(width: 10),
                OutlinedButton(
                  onPressed: _saving ? null : _edit,
                  child: const Text('Edit'),
                ),
              ],
            ),
          ],
        ),
      ),
      if (guesses.any((g) => g.han != chosen.han)) ...[
        const SizedBox(height: 18),
        const Text(
          'Other guesses',
          style: TextStyle(fontWeight: FontWeight.w700),
        ),
        for (final guess in guesses.where((g) => g.han != chosen.han))
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Han(guess.han),
            subtitle: Text('${guess.pinyin} · ${guess.english}'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => setState(() => _chosen = guess),
          ),
      ],
    ];
  }
}

/// Type or correct the word. The pinyin comes from the AI server.
class _EditDialog extends StatefulWidget {
  const _EditDialog({this.guess});

  final Guess? guess;

  @override
  State<_EditDialog> createState() => _EditDialogState();
}

class _EditDialogState extends State<_EditDialog> {
  final _form = GlobalKey<FormState>();
  late final _han = TextEditingController(text: widget.guess?.han);
  late final _english = TextEditingController(text: widget.guess?.english);
  bool _busy = false;
  String? _error;

  // The Chinese word follows the English one, but what the learner typed in
  // Chinese is never replaced.
  Timer? _pause;
  bool _typedHan = false, _translating = false;
  String _asked = '';
  String? _hint;

  @override
  void dispose() {
    _pause?.cancel();
    _han.dispose();
    _english.dispose();
    super.dispose();
  }

  void _englishChanged(String text) {
    _pause?.cancel();
    final english = text.trim();
    if (_typedHan || english.isEmpty || english == _asked) return;
    _pause = Timer(
      const Duration(milliseconds: 700),
      () => _translate(english),
    );
  }

  Future<void> _translate(String english) async {
    _asked = english;
    setState(() {
      _translating = true;
      _hint = null;
    });
    String? han, hint;
    try {
      han = await context.read<AppState>().ai.translate(english);
    } on ApiException catch (error) {
      hint = error.message;
    }
    // The learner may have typed on in the meantime.
    if (!mounted || english != _asked) return;
    setState(() {
      _translating = false;
      if (_typedHan) return;
      if (han != null) _han.text = han;
      _hint = han == null ? hint : 'Translated from “$english”';
      _error = null;
    });
  }

  Future<void> _done() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _busy = true);
    try {
      final han = _han.text.trim();
      final lesson = await context.read<AppState>().ai.lesson(han);
      if (!mounted) return;
      Navigator.pop(
        context,
        Guess(
          han: han,
          pinyin: lesson.characters.map((c) => c.pinyin).join(),
          english: _english.text.trim(),
          label: widget.guess?.label ?? '',
        ),
      );
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = error.message;
      });
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Which word is it?'),
    content: Form(
      key: _form,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextFormField(
            controller: _han,
            onChanged: (text) => setState(() {
              _typedHan = text.trim().isNotEmpty;
              _hint = null;
            }),
            decoration: InputDecoration(
              labelText: 'Chinese characters',
              helperText: _translating ? 'Translating…' : _hint,
              helperMaxLines: 3,
              errorText: _error,
              errorMaxLines: 4,
            ),
            validator: (text) =>
                RegExp(r'^[\u4e00-\u9fff]{1,8}$').hasMatch(text!.trim())
                ? null
                : '1 to 8 Chinese characters',
          ),
          const SizedBox(height: 12),
          TextFormField(
            controller: _english,
            autofocus: true,
            maxLength: 80,
            onChanged: _englishChanged,
            decoration: const InputDecoration(
              labelText: 'Meaning in English',
              helperText: 'The Chinese word follows.',
              helperMaxLines: 3,
            ),
            validator: (text) =>
                text!.trim().isEmpty ? 'Enter the meaning' : null,
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: _busy || _translating ? null : _done,
        child: const Text('Done'),
      ),
    ],
  );
}
