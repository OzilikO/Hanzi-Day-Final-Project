import 'package:material_ui/material_ui.dart';

import 'theme.dart';

/// One message of a chat: the learner's on the right, the answer on the left.
class ChatBubble extends StatelessWidget {
  const ChatBubble(
    this.text, {
    super.key,
    required this.fromLearner,
    this.faint = false,
  });

  final String text;
  final bool fromLearner;
  final bool faint; // still waiting for the answer

  @override
  Widget build(BuildContext context) => Align(
    alignment: fromLearner ? Alignment.centerRight : Alignment.centerLeft,
    child: Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      constraints: BoxConstraints(
        maxWidth: MediaQuery.sizeOf(context).width * 0.8,
      ),
      decoration: BoxDecoration(
        color: fromLearner ? HanziColors.redSoft : HanziColors.card,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: HanziColors.line),
      ),
      child: SelectableText(
        text,
        style: TextStyle(color: faint ? HanziColors.muted : HanziColors.ink),
      ),
    ),
  );
}

/// The text field at the bottom of a chat.
class ChatField extends StatelessWidget {
  const ChatField({
    super.key,
    required this.controller,
    required this.maxLength,
    required this.onSend,
  });

  final TextEditingController controller;
  final int maxLength;
  final ValueChanged<String>? onSend; // null: waiting for an answer

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 0, 8, 12),
    child: Row(
      children: [
        Expanded(
          child: TextField(
            controller: controller,
            maxLength: maxLength,
            minLines: 1,
            maxLines: 4,
            textInputAction: TextInputAction.send,
            onSubmitted: onSend,
            decoration: const InputDecoration(
              hintText: 'Your question',
              counterText: '',
            ),
          ),
        ),
        IconButton(
          onPressed: onSend == null ? null : () => onSend!(controller.text),
          icon: const Icon(Icons.send),
          color: HanziColors.action,
          tooltip: 'Send',
        ),
      ],
    ),
  );
}
