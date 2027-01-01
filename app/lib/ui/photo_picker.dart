import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

/// A photo from the camera or the gallery, small enough to be sent. Null: none
/// was taken, and the learner knows why.
Future<Uint8List?> pickPhoto(BuildContext context, ImageSource source) async {
  final messenger = ScaffoldMessenger.of(context);
  try {
    final file = await ImagePicker().pickImage(
      source: source,
      maxWidth: 1600,
      maxHeight: 1600,
      imageQuality: 88,
    );
    return await file?.readAsBytes();
  } on Exception {
    messenger.showSnackBar(
      const SnackBar(content: Text('The camera could not be opened.')),
    );
    return null;
  }
}
