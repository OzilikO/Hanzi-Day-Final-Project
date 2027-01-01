import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/tutor.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'chat.dart';
import 'theme.dart';
import 'widgets.dart';

/// Chat with the tutor. The conversation is not saved.
class TutorPage extends StatefulWidget {
  const TutorPage({super.key, this.question = ''});

  final String question; // already in the text field, not sent yet

  @override
  State<TutorPage> createState() => _TutorPageState();
}

class _TutorPageState extends State<TutorPage> {
  static const _ideas = [
    'What should I practise today?',
    'Make a sentence with my newest word.',
    'How does the third tone work?',
  ];

  late final _text = TextEditingController(text: widget.question);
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
                  const ChatBubble(
                    'Thinking…',
                    fromLearner: false,
                    faint: true,
                  ),
                for (final message in _messages.reversed)
                  ChatBubble(message.text, fromLearner: message.fromLearner),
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
          ChatField(
            controller: _text,
            maxLength: 500,
            onSend: _waiting ? null : _send,
          ),
        ],
      ),
    ),
  );
}
