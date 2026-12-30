import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/tutor.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'theme.dart';
import 'widgets.dart';

/// Chat with the tutor. The conversation is not saved.
class TutorPage extends StatefulWidget {
  const TutorPage({super.key});

  @override
  State<TutorPage> createState() => _TutorPageState();
}

class _TutorPageState extends State<TutorPage> {
  static const _ideas = [
    'What should I practise today?',
    'Make a sentence with my newest word.',
    'How does the third tone work?',
  ];

  final _text = TextEditingController();
  final List<ChatMessage> _messages = [];
  bool _waiting = false;
  String? _error;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _send(String text) async {
    final question = text.trim();
    if (question.isEmpty || _waiting) return;
    setState(() {
      _messages.add(ChatMessage(question, fromLearner: true));
      _waiting = true;
      _error = null;
      _text.clear();
    });
    try {
      final reply = await context.read<AppState>().askTutor(_messages);
      _messages.add(ChatMessage(reply, fromLearner: false));
    } on ApiException catch (failure) {
      if (!mounted) return; // left the chat meanwhile
      _error = failure.message;
      _messages.removeLast(); // back into the text field, to try again
      _text.text = question;
    }
    if (mounted) setState(() => _waiting = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Your tutor')),
    body: SafeArea(
      child: Column(
        children: [
          Expanded(
            child: ListView(
              reverse: true, // the newest message stays above the keyboard
              padding: const EdgeInsets.all(16),
              children: [
                if (_error case final error?)
                  FeedbackBox(status: 'fail', title: 'No answer.', text: error),
                if (_waiting)
                  const _Bubble(
                    ChatMessage('Thinking…', fromLearner: false),
                    faint: true,
                  ),
                for (final message in _messages.reversed) _Bubble(message),
                if (_messages.isEmpty) ...[
                  for (final idea in _ideas.reversed)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: ActionChip(
                        label: Text(idea),
                        onPressed: () => _send(idea),
                      ),
                    ),
                  const Padding(
                    padding: EdgeInsets.only(bottom: 12),
                    child: Text(
                      'Ask me about your words, a sentence or a tone. '
                      'I am an AI and can make mistakes.',
                      style: TextStyle(color: HanziColors.muted),
                    ),
                  ),
                ],
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 8, 12),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _text,
                    maxLength: 500,
                    minLines: 1,
                    maxLines: 4,
                    textInputAction: TextInputAction.send,
                    onSubmitted: _send,
                    decoration: const InputDecoration(
                      hintText: 'Your question',
                      counterText: '',
                    ),
                  ),
                ),
                IconButton(
                  onPressed: _waiting ? null : () => _send(_text.text),
                  icon: const Icon(Icons.send),
                  color: HanziColors.action,
                  tooltip: 'Send',
                ),
              ],
            ),
          ),
        ],
      ),
    ),
  );
}

class _Bubble extends StatelessWidget {
  const _Bubble(this.message, {this.faint = false});

  final ChatMessage message;
  final bool faint;

  @override
  Widget build(BuildContext context) => Align(
    alignment: message.fromLearner
        ? Alignment.centerRight
        : Alignment.centerLeft,
    child: Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      constraints: BoxConstraints(
        maxWidth: MediaQuery.sizeOf(context).width * 0.8,
      ),
      decoration: BoxDecoration(
        color: message.fromLearner ? HanziColors.redSoft : HanziColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: HanziColors.line),
      ),
      child: SelectableText(
        message.text,
        style: TextStyle(color: faint ? HanziColors.muted : HanziColors.ink),
      ),
    ),
  );
}
