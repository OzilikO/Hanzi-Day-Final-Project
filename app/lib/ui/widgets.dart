import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/word.dart';
import '../services/api_client.dart';
import '../state/app_state.dart';
import 'theme.dart';

/// Chinese text. The locale picks the simplified Chinese form of a character;
/// without it a phone may show the Japanese one.
class Han extends StatelessWidget {
  const Han(
    this.text, {
    super.key,
    this.size = 22,
    this.weight = FontWeight.w600,
    this.color,
  });

  final String text;
  final double size;
  final FontWeight weight;
  final Color? color;

  @override
  Widget build(BuildContext context) => Text(
    text,
    locale: const Locale.fromSubtags(languageCode: 'zh', scriptCode: 'Hans'),
    style: TextStyle(
      fontSize: size,
      fontWeight: weight,
      color: color,
      height: 1.25,
    ),
  );
}

/// The red seal with 汉, the logo of the app.
class Seal extends StatelessWidget {
  const Seal({super.key, this.size = 36});

  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    padding: EdgeInsets.all(size / 12),
    decoration: BoxDecoration(
      color: HanziColors.seal,
      borderRadius: BorderRadius.circular(size / 4),
    ),
    child: Container(
      alignment: Alignment.center,
      decoration: BoxDecoration(
        border: Border.all(color: Colors.white70),
        borderRadius: BorderRadius.circular(size / 6),
      ),
      child: ExcludeSemantics(
        child: MediaQuery.withNoTextScaling(
          child: Han('汉', size: size * 0.5, color: Colors.white),
        ),
      ),
    ),
  );
}

/// The white rounded box used on every screen.
class PaperCard extends StatelessWidget {
  const PaperCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.onTap,
    this.color = HanziColors.card,
  });

  final Widget child;
  final EdgeInsets padding;
  final VoidCallback? onTap;
  final Color color;

  @override
  Widget build(BuildContext context) => Material(
    color: color,
    shape: RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(16),
      side: const BorderSide(color: HanziColors.line),
    ),
    clipBehavior: Clip.antiAlias,
    child: InkWell(
      onTap: onTap,
      child: Padding(padding: padding, child: child),
    ),
  );
}

/// Small capital letters above a title.
class Overline extends StatelessWidget {
  const Overline(this.text, {super.key, this.color = HanziColors.action});

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Text(
    text.toUpperCase(),
    style: TextStyle(
      fontSize: 12,
      fontWeight: FontWeight.w700,
      letterSpacing: 1.6,
      color: color,
    ),
  );
}

/// Pinyin, characters and meaning, centered.
class WordHeadline extends StatelessWidget {
  const WordHeadline({
    super.key,
    required this.han,
    required this.pinyin,
    required this.english,
  });

  final String han;
  final String pinyin;
  final String english;

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Text(
        pinyin,
        style: const TextStyle(
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: HanziColors.action,
        ),
      ),
      FittedBox(child: Han(han, size: 64)),
      Text(
        english,
        style: const TextStyle(fontSize: 16, color: HanziColors.muted),
      ),
    ],
  );
}

/// A whole photo in its own shape, nothing cut off: as wide as the page, or
/// narrower when it would be higher than [maxPart] of the screen.
class WholePhoto extends StatelessWidget {
  const WholePhoto(
    this.photo, {
    super.key,
    required this.label,
    this.maxPart = 0.45,
  });

  /// The photo of a saved word. Only for a word that has one.
  WholePhoto.ofWord(
    BuildContext context,
    SavedWord word, {
    super.key,
    this.maxPart = 0.45,
  }) : photo = NetworkImage(
         context.read<AppState>().cloud.photoUrl(word.id),
         headers: context.read<AppState>().cloud.headers,
       ),
       label = 'Your photo of ${word.english}';

  final ImageProvider photo;
  final String label;
  final double maxPart;

  @override
  Widget build(BuildContext context) => Center(
    child: ConstrainedBox(
      constraints: BoxConstraints(
        maxHeight: MediaQuery.sizeOf(context).height * maxPart,
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(16),
        child: Image(
          image: photo,
          semanticLabel: label,
          frameBuilder: (_, image, frame, _) =>
              frame == null ? const SizedBox(height: 170) : image,
          errorBuilder: (_, _, _) => const SizedBox.shrink(),
        ),
      ),
    ),
  );
}

/// The small photo of a saved word in a list, or its first character when it
/// has none.
class WordPhoto extends StatelessWidget {
  const WordPhoto({super.key, required this.word});

  static const size = 46.0;

  final SavedWord word;

  @override
  Widget build(BuildContext context) {
    final placeholder = Container(
      width: size,
      height: size,
      color: HanziColors.jadeSoft,
      alignment: Alignment.center,
      child: Han(word.han.characters.first, color: HanziColors.jade),
    );
    final cloud = context.read<AppState>().cloud;
    return ClipRRect(
      borderRadius: BorderRadius.circular(10),
      child: word.hasPhoto
          ? Image.network(
              cloud.photoUrl(word.id),
              headers: cloud.headers,
              width: size,
              height: size,
              fit: BoxFit.cover,
              cacheWidth: 200,
              semanticLabel: 'Your photo of ${word.english}',
              errorBuilder: (_, _, _) => placeholder,
            )
          : placeholder,
    );
  }
}

/// Plays a text with the native voice.
class SpeakButton extends StatefulWidget {
  const SpeakButton(this.text, {super.key, this.label});

  final String text;
  final String? label; // with a label: a wide button

  @override
  State<SpeakButton> createState() => _SpeakButtonState();
}

class _SpeakButtonState extends State<SpeakButton> {
  bool _busy = false;

  Future<void> _speak() async {
    setState(() => _busy = true);
    await tryOrTell(context, () => context.read<AppState>().speak(widget.text));
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final icon = _busy
        ? const SizedBox.square(
            dimension: 20,
            child: CircularProgressIndicator(strokeWidth: 2),
          )
        : const Icon(Icons.volume_up_outlined);
    final onPressed = _busy ? null : _speak;
    final label = widget.label;
    if (label != null) {
      return OutlinedButton.icon(
        onPressed: onPressed,
        icon: icon,
        label: Text(label),
      );
    }
    return IconButton(
      onPressed: onPressed,
      icon: icon,
      color: HanziColors.action,
      tooltip: 'Listen to ${widget.text}',
    );
  }
}

/// Icon, text and one button: nothing here yet, or something went wrong.
class MessageCard extends StatelessWidget {
  const MessageCard({
    super.key,
    required this.icon,
    required this.title,
    required this.text,
    this.button,
    this.onPressed,
  });

  final IconData icon;
  final String title;
  final String text;
  final String? button;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => PaperCard(
    padding: const EdgeInsets.all(24),
    child: SizedBox(
      width: double.infinity,
      child: Column(
        children: [
          Icon(icon, size: 34, color: HanziColors.action),
          const SizedBox(height: 10),
          Text(
            title,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 6),
          Text(
            text,
            textAlign: TextAlign.center,
            style: const TextStyle(color: HanziColors.muted),
          ),
          if (button != null) ...[
            const SizedBox(height: 16),
            FilledButton(onPressed: onPressed, child: Text(button!)),
          ],
        ],
      ),
    ),
  );
}

/// Green, amber or red text box for feedback.
class FeedbackBox extends StatelessWidget {
  const FeedbackBox({
    super.key,
    required this.status,
    required this.title,
    required this.text,
    this.picture,
  });

  final String status; // good, warn, fail
  final Widget? picture; // instead of the icon
  final String title;
  final String text;

  @override
  Widget build(BuildContext context) {
    final (color, background, icon) = switch (status) {
      'good' => (HanziColors.jade, HanziColors.jadeSoft, Icons.check),
      'warn' => (HanziColors.amber, HanziColors.amberSoft, Icons.info_outline),
      _ => (HanziColors.action, HanziColors.redSoft, Icons.close),
    };
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          picture ?? Icon(icon, size: 20, color: color),
          const SizedBox(width: 8),
          Expanded(
            child: Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: '$title  ',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  TextSpan(text: text),
                ],
              ),
              style: TextStyle(color: color),
            ),
          ),
        ],
      ),
    );
  }
}

/// Run a request; when it fails, show the reason at the bottom of the screen.
/// Returns whether it worked.
Future<bool> tryOrTell(
  BuildContext context,
  Future<void> Function() action,
) async {
  final messenger = ScaffoldMessenger.of(context);
  try {
    await action();
    return true;
  } on ApiException catch (error) {
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(error.message)));
    return false;
  }
}

Future<T?> openPage<T>(BuildContext context, Widget page) =>
    Navigator.of(context).push<T>(MaterialPageRoute(builder: (_) => page));

/// Why the front camera gives nothing. [use]: what needs it, e.g. "The lip
/// check"; [model]: the file that is downloaded for it.
String cameraProblem(
  Object error, {
  required String use,
  required String model,
}) => switch (error) {
  PlatformException(code: 'camera_denied') =>
    '$use needs the camera. Allow it for HanziDay in the phone’s settings. '
        'Pictures are not stored or sent.',
  PlatformException() => 'The camera could not be opened.',
  _ =>
    'The $model is not ready. It is downloaded the first time, so check the '
        'internet connection.',
};
