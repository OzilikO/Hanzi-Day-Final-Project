import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/help.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'capture.dart';
import 'chat.dart';
import 'profile_page.dart';
import 'review_page.dart';
import 'servers_dialog.dart';
import 'theme.dart';
import 'tutor_page.dart';
import 'widgets.dart';

/// Questions about the app. The help bot on the server finds the help text that
/// fits; the topics below work without it, so also without the internet.
class HelpPage extends StatefulWidget {
  const HelpPage({super.key});

  /// Where the button of a topic leads.
  static const pages = {
    'today',
    'capture',
    'words',
    'progress',
    'review',
    'tutor',
    'profile',
    'servers',
  };

  @override
  State<HelpPage> createState() => _HelpPageState();
}

/// A question with its answer.
class _Entry {
  _Entry(this.question);

  final String question;
  HelpAnswer? answer; // null: still waiting
}

class _HelpPageState extends State<HelpPage> {
  final _text = TextEditingController();
  final List<_Entry> _entries = [];
  List<HelpTopic> _topics = const [];
  String? _error;

  late final _state = context.read<AppState>();
  bool get _loggedIn => _state.session == Session.loggedIn;
  bool get _waiting => _entries.isNotEmpty && _entries.last.answer == null;

  @override
  void initState() {
    super.initState();
    rootBundle.loadString('assets/help.json').then((text) {
      if (mounted) setState(() => _topics = HelpTopic.parse(text));
    });
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _ask(String text) async {
    final question = text.trim();
    if (question.isEmpty || _waiting) return;
    final entry = _Entry(question);
    FocusScope.of(context).unfocus(); // room for a long answer
    setState(() {
      _entries.add(entry);
      _error = null;
      _text.clear();
    });
    try {
      final answer = await _state.cloud.askHelp(question);
      if (mounted) setState(() => entry.answer = answer);
    } on ApiException catch (failure) {
      if (!mounted) return;
      setState(() {
        _error = failure.message;
        _entries.remove(entry); // back into the text field, to try again
        _text.text = question;
      });
    }
  }

  void _show(HelpTopic topic) {
    if (_waiting) return;
    setState(() {
      _error = null;
      _entries.add(
        _Entry(topic.title)
          ..answer = HelpAnswer(topic: topic, others: const []),
      );
    });
  }

  void _open(String page, String question) {
    final ready = _state.profile != null && _state.progress != null;
    switch (page) {
      case 'servers':
        showServersDialog(context);
      case 'tutor':
        openPage(context, TutorPage(question: question));
      case 'capture':
        captureWord(context);
      case 'review' when ready:
        openPage(context, const ReviewPage());
      case 'profile' when ready:
        openPage(context, const ProfilePage());
      case 'today' || 'words' || 'progress' when ready:
        _state.showTab(HomeTab.values.byName(page));
        Navigator.of(context).popUntil((route) => route.isFirst);
      default: // the words are not loaded: the first page says why
        Navigator.of(context).popUntil((route) => route.isFirst);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Help')),
    body: SafeArea(
      child: Column(
        children: [
          Expanded(
            child: ListView(
              // The newest answer stays above the keyboard.
              reverse: _entries.isNotEmpty,
              padding: const EdgeInsets.all(16),
              children: [
                if (_entries.isEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: Text(
                      _loggedIn
                          ? 'Ask how something in the app works, or choose a '
                                'topic.'
                          : 'Choose a topic. Log in to ask your own questions.',
                      style: const TextStyle(color: HanziColors.muted),
                    ),
                  ),
                if (_error case final error?)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: FeedbackBox(
                      status: 'fail',
                      title: 'No answer.',
                      text: error,
                    ),
                  ),
                if (_entries.isNotEmpty && _error == null)
                  ..._answer(_entries.last)
                else
                  _topicList(),
                for (final entry in _entries.reversed.skip(
                  _error == null ? 1 : 0,
                )) ...[
                  ChatBubble(_textOf(entry.answer), fromLearner: false),
                  ChatBubble(entry.question, fromLearner: true),
                ],
              ],
            ),
          ),
          if (_loggedIn)
            ChatField(
              controller: _text,
              maxLength: 300,
              onSend: _waiting ? null : _ask,
            ),
        ],
      ),
    ),
  );

  static String _textOf(HelpAnswer? answer) => answer == null
      ? 'Looking for the answer…'
      : answer.topic?.answer ??
            'I do not know that. I can only help with what is in the app.';

  /// The last answer with its buttons, from the bottom up.
  List<Widget> _answer(_Entry entry) {
    final answer = entry.answer;
    final topic = answer?.topic;
    final asked = topic?.title != entry.question;
    return [
      if (answer != null) ...[
        TextButton.icon(
          onPressed: () => setState(_entries.clear),
          icon: const Icon(Icons.list),
          label: const Text('All topics'),
        ),
        if (answer.others.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: _chips(
              topic == null ? 'Maybe one of these helps:' : 'Or did you mean:',
              answer.others,
            ),
          ),
        if (topic?.page case final page?
            when HelpPage.pages.contains(page) &&
                (_loggedIn || page == 'servers'))
          Align(
            alignment: Alignment.centerLeft,
            child: Padding(
              padding: const EdgeInsets.only(top: 8),
              child: FilledButton(
                onPressed: () => _open(page, asked ? entry.question : ''),
                child: Text(topic!.button!),
              ),
            ),
          ),
      ],
      ChatBubble(_textOf(answer), fromLearner: false, faint: answer == null),
      ChatBubble(entry.question, fromLearner: true),
    ];
  }

  Widget _topicList() => _chips(null, _topics);

  Widget _chips(String? title, List<HelpTopic> topics) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      if (title != null) ...[
        Text(title, style: const TextStyle(color: HanziColors.muted)),
        const SizedBox(height: 4),
      ],
      Wrap(
        spacing: 8,
        children: [
          for (final topic in topics)
            ActionChip(label: Text(topic.title), onPressed: () => _show(topic)),
        ],
      ),
    ],
  );
}
