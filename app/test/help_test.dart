import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/help.dart';
import 'package:hanziday/ui/help_page.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';

void main() {
  final topics = HelpTopic.parse(File('assets/help.json').readAsStringSync());
  HelpTopic topic(String id) => topics.firstWhere((t) => t.id == id);

  setUp(rootBundle.clear);

  Future<TestApp> open(
    WidgetTester tester, {
    bool loggedIn = true,
    bool offline = false,
  }) async {
    final app = TestApp(token: loggedIn ? 'secret' : null)
      ..servers.words = [FakeServers.word(7, '杯子', 'bēizi', 'cup')]
      ..servers.offline = offline;
    await app.start(tester);
    await tester.tap(
      offline
          ? find.widgetWithText(TextButton, 'Help')
          : find.byTooltip('Help'),
    );
    // The topics come from a real file, which the clock of a test ignores.
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 100)),
    );
    await tester.pumpAndSettle();
    return app;
  }

  Future<void> ask(WidgetTester tester, String question) async {
    await tester.enterText(find.byType(TextField), question);
    await tester.tap(find.byTooltip('Send'));
    await tester.pumpAndSettle();
  }

  test('the topics are those of the help bot', () {
    expect(
      jsonDecode(File('assets/help.json').readAsStringSync()),
      jsonDecode(File('../help-bot/help.json').readAsStringSync()),
    );
    for (final topic in topics) {
      expect(topic.button == null, topic.page == null, reason: topic.id);
      if (topic.page != null) expect(HelpPage.pages, contains(topic.page));
    }
    // Every page is used.
    expect({for (final t in topics) ?t.page}, HelpPage.pages);
  });

  testWidgets('a question is answered, the button opens the page', (
    tester,
  ) async {
    final app = await open(tester);
    app.servers.help = (answer: 'goal', others: ['progress', 'review']);
    await ask(tester, ' how do i set my goal ');
    expect(jsonDecode(app.servers.last('/api/help').body), {
      'question': 'how do i set my goal',
    });
    expect(find.text(topic('goal').answer), findsOneWidget);
    expect(find.text('Or did you mean:'), findsOneWidget);

    await tapOn(tester, find.text(topic('progress').title));
    expect(find.text(topic('progress').answer), findsOneWidget);
    await tapOn(tester, find.text('Open my progress'));
    expect(find.byType(HelpPage), findsNothing);
    final bar = tester.widget<NavigationBar>(find.byType(NavigationBar));
    expect(bar.selectedIndex, 3);
  });

  testWidgets('every button opens its page', (tester) async {
    final opens = {
      'profile': find.text('Delete account', skipOffstage: false),
      'review': find.text('Show the answer'),
      'offline': find.byType(AlertDialog),
      'words': find.text('杯子'),
      'capture': find.text('Take a photo'),
    };
    for (final MapEntry(key: id, value: page) in opens.entries) {
      await open(tester);
      await tapOn(tester, find.text(topic(id).title));
      await tapOn(tester, find.text(topic(id).button!));
      expect(page, findsWidgets, reason: id);
      await tester.pumpWidget(const SizedBox()); // a new app for the next one
    }
  });

  testWidgets('an unknown question gets topics, not an answer', (tester) async {
    final app = await open(tester);
    app.servers.help = (answer: null, others: ['words', 'tutor']);
    await ask(tester, 'Is there a dark mode?');
    expect(find.textContaining('I do not know that.'), findsOneWidget);
    expect(find.text('Maybe one of these helps:'), findsOneWidget);
    expect(find.byType(FilledButton), findsNothing);
    await tapOn(tester, find.text('All topics'));
    expect(find.text(topics.first.title), findsOneWidget);
  });

  testWidgets('a question about Chinese goes on to the tutor', (tester) async {
    final app = await open(tester);
    app.servers.help = (answer: 'tutor', others: []);
    await ask(tester, 'What does 了 mean?');
    await tapOn(tester, find.text('Ask the tutor'));
    expect(find.byType(HelpPage), findsNothing);
    // In the text field, but not sent: the learner decides.
    expect(find.widgetWithText(TextField, 'What does 了 mean?'), findsOneWidget);
    expect(app.servers.log, isNot(contains('POST /api/tutor/chat')));
  });

  testWidgets('without the help bot the topics still work', (tester) async {
    final app = await open(tester);
    app.servers.helpStatus = 503;
    await ask(tester, 'How do I log out?');
    expect(find.textContaining('The help bot does not answer'), findsOneWidget);
    expect(find.text('How do I log out?'), findsOneWidget); // not lost
    await tapOn(tester, find.text(topic('logout').title));
    expect(find.text(topic('logout').answer), findsOneWidget);
  });

  testWidgets('help without a connection', (tester) async {
    await open(tester, offline: true);
    await tapOn(tester, find.text(topic('offline').title));
    expect(find.text(topic('offline').answer), findsOneWidget);
    await tapOn(tester, find.text('Server addresses'));
    expect(find.byType(AlertDialog), findsOneWidget);
  });

  testWidgets('help before the login has topics only', (tester) async {
    await open(tester, loggedIn: false);
    expect(find.byType(TextField), findsNothing);
    await tapOn(tester, find.text(topic('password').title));
    expect(find.text(topic('password').answer), findsOneWidget);
    await tapOn(tester, find.text('All topics'));
    await tapOn(tester, find.text(topic('profile').title));
    expect(find.byType(FilledButton), findsNothing); // no profile yet
  });
}
