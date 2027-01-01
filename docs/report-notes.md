# Notes for the final report

Results and design decisions to use in the 2-page report and the presentation.
Newest at the bottom of each section. Numbers come from the test recordings in
`ai-server/tests/data/speech/` (Azure's Mandarin voice, some with a tone changed
on purpose) and from synthetic voices in `ai-server/tests/test_tones.py`.

## 1. Object recognition: ready-made models (no training)

Training our own model is out of scope, so ready-made MediaPipe models trained
on COCO (80 objects) are compared. First test on `tests/data/cup.jpg`, 10 runs
on the laptop CPU:

| Model | File size | Cup found with | Time per photo |
|---|---|---|---|
| efficientdet_lite0 (default) | 14 MB | 0.83 | 41 ms |
| efficientdet_lite2 | 23 MB | 0.92 | 121 ms |
| ssd_mobilenet_v2 | 11 MB | 0.74 | 29 ms |

Done on 2026-12-30: MediaPipe against Hugging Face on 311 labelled photos. The
table is in `ai-server/README.md` ("Models"). In short: RT-DETRv2 shows the main
object among its three words on 88% of the photos, EfficientDet-Lite0 on 79%
(p < 0.001), but it is 5 times slower on the processor and needs PyTorch.

RT-DETRv2 for the phone (2026-12-30): the same model as one ONNX file
(`onnx-community/rtdetr_v2_r18vd-ONNX`, ONNX Runtime 1.32, no PyTorch), first
measured on the PC with the same 311 photos. Time: median of 40 photos, 4
threads.

| File | Size | First word right | In the 3 words | Time per photo (PC) |
|---|---|---|---|---|
| 32-bit | 81 MB | 66% | 88% | 201 ms |
| **16-bit** | **41 MB** | **66%** | **88%** | **202 ms** |
| 8-bit integers | 21 MB | not measured | not measured | 4435 ms |

The 16-bit file gives the same three words as the 32-bit one on 309 of 311
photos, at half the size, so it is the one to try on the phone. The 8-bit file is
20 times slower here, so its accuracy was not measured.

On the phone (Galaxy S23 FE; table and method in `phone-benchmark/README.md`):

- RT-DETRv2 finds the same as on the PC (88% in the 3 words, MediaPipe 79%) and
  needs 0.5 to 0.6 s per photo; MediaPipe needs 0.05 to 0.06 s. Half a second is
  fine for one photo, so the better model is now the default, on the phone.
- Sending the photo to the PC's graphics card is often faster (0.22 s), but the
  Wi-Fi makes it uneven: 10% of the photos took 1.2 s or more, while the PC itself
  always needed about 0.1 s.
- On the phone it also works without the PC, and the model does not need the photo
  to leave the phone.
- Not every accelerator helps: XNNPACK was twice as slow as the plain processor.
- Found by testing on the phone: the release build of the app stopped at the start,
  because the code shrinker removed a class of ML Kit. No unit test could see it.

## 2. Pronunciation: why our own tone check is needed

- Azure AI Speech pronunciation assessment works for Mandarin, but it does
  **not detect tones**. It scores the consonants and vowels of each syllable.
- Idea tested: use Azure's speech recognition confidence (N-best) to detect
  tone errors. It returned only one hypothesis for Mandarin, and the
  confidence is influenced by the language model (common words win), so it
  cannot say *which* tone was said. Kept only as an extra signal.
- Our tone check: voice pitch with Praat (parselmouth), cut at Azure's
  syllable times, turned into semitones relative to the speaker's voice, and
  compared with the ideal shape of each tone. librosa's pYIN was tried first
  but lost the voice in whole syllables (a full tone 4); Praat did not.

| Recording | Azure alone | Azure + our tone check |
|---|---|---|
| 苹果, correct | 100 | 85 good |
| 苹果, guǒ said with tone 1 | 98.8 | 54 fail ("tone 3 too flat") |
| 好, said with tone 4 | 94.0 | 37 fail ("tone 3 fell like tone 4") |
| 你好, correct (nǐ spoken as ní) | 97.6 | 88 good |
| 杯子, correct (neutral tone zi) | 100 | 96 good |

Speed: Azure 0.5-0.9 s per word, our tone check about 10 ms.

Other findings:
- Azure's voice, asked for a "wrong" tone, sometimes says almost the right
  one (好 with tone 2 sounded nearly like tone 3), so computer-made wrong tones
  are weak test data. Real recordings with deliberate mistakes are needed.
- Azure's voice drops the small final rise of tone 3 (guǒ falls and stays
  low), which is also common in real speech. The tone 3 templates allow it.
- Azure joins 你好 into one "syllable" entry (because of the 3 + 3 tone
  change); its per-character phoneme list is used instead (bug found by a
  user test on 2026-12-26).

## 3. Experiment: forgiving the edges of a syllable (coarticulation)

Observation from testing with my own voice: at the end of a syllable the voice
already moves towards the next tone (saying bēi, the pitch bends towards zi),
and the start of a syllable still carries the end of the previous one.

### 3a. End of the syllable (commit 497f33a)

In every syllable except the word's last one, the last 15% counts only 20%
in the template comparison and is ignored by the feedback rules. The last
syllable keeps it (no next tone, and the tone 3 final rise is there).

| Synthetic case (end bent towards the next tone) | Before | After |
|---|---|---|
| tone 1 bending down 4 st (bēi before zi) | 74, "tone 1 drifted down" | 92, no issue |
| tone 2 dropping 3 st towards a tone 4 | 85 | 95 |
| tone 4 turning up 3 st towards a tone 1 | 85 | 94 |

### 3b. Start of the syllable

Same idea for the first 15% of every syllable except the word's first one.
15 synthetic syllables (5 tone shapes × start bent +3, 0, -3 semitones), as
non-first syllables:

| Variant | Judged right (closest tone and no false feedback) |
|---|---|
| no start allowance | 12 / 15 (tone 1 starting high was taken for tone 3, score 43) |
| start counts less in the template comparison | 12 / 15, scores higher (that tone 1: 94) |
| ... and the rules ignore the start for every tone | 9 / 15: every tone 3 got "needs a lower dip" |
| ... and the rules ignore the start except for tone 3 (**chosen**) | 13 / 15 |

Why tone 3 is different: its drop happens right at the start, so ignoring the
start hides the most important part of the tone.

Side effect: the wrong-tone guǒ (said with tone 1) rose from 50 to 57, which
is "warn" instead of "fail". Added rule: when both checks agree that another
tone was said (the closest shape is another tone *and* the rules find a
problem), the syllable fails (at most 54), because a wrong tone changes the
meaning of the word. With it the result is 54 fail again.

Remaining 2 / 15: a tone 3 that starts already low (after a tone that ended
low) gets "too flat" / "needs a lower dip" although its shape score is high
(95-96). Fixing it needs the syllable's height compared with the speaker's
voice, not only its shape.

## 4. Test set from a native speaker (recording session)

To measure the tone check on a real voice, the `/session` page guides my
Chinese teacher through 50 cards (English only, no typing of tone numbers):

| Section | Cards | What it tests |
|---|---|---|
| Single syllables | 8 | the four tones alone, plus 2 deliberate mistakes |
| Two syllables | 14 | 7 words with a voicing gap between the syllables (老师, 苹果, ...) and 7 without (老妈, 牛奶, ...) |
| Tone mistakes on purpose | 14 | one syllable said with a wrong tone: does the app fail it? |
| Tone changes and light tones | 8 | 你好, 不是, 一个 said right and without the tone change; 杯子, 你们 |
| Faster speech | 6 | the same words faster: more coarticulation |

The "gap" / "no gap" split is there for the boundary problem (section 5):
without a voicing gap the cut between syllables is harder to find.
The "mistake" buttons play Azure's voice with forced tones (SSML
`<phoneme alphabet="sapi" ph="lao 3 shi 4">`), so the teacher hears what is
asked. After each card the page shows the tone the app heard, with a note
that the app can be wrong: the teacher should say what is right, not chase a
score. `evaluate_recordings.py` prints the results per section, per boundary
type and per speaker.

Results: *(to fill in after the session)*.

## 5. Known issues / next steps

- **Syllable boundaries vs. tones** (seen on 老师 lǎo shī with my own voice):
  the cut between syllables does not always match where the tone changes, so
  the end of lǎo and the start of shī get mixed up, and a piece of one tone
  is graded as the other. The cut comes from Azure's syllable times. To try
  later: move the cut to the nearest pitch break or voicing gap, or to the
  point where the curve best splits into the two expected tone shapes.
- Tone 3 after a low-ending tone (see 3b).
- **Neutral tones from pypinyin**: pypinyin knows the neutral tone only for
  some words (子, 们 endings). 谢谢 comes out as xiè xiè, and also 妈妈, 东西,
  朋友 get full tones, so a correct light second syllable can be graded as a
  wrong tone. Fix later with a small list of neutral-tone words.
- On my own "guǒ with tone 1" recording, píng (said correctly but rather
  flat) also fails: a false alarm of the wrong-tone cap. The teacher's
  recordings will show how often this happens.
- All thresholds were tuned on Azure's voice and synthetic voices; record
  real learners (and myself with deliberate mistakes) to tune and to measure
  accuracy.

## 6. Ready-made speech models instead of our own rules (2026-12-30)

After the instructor's feedback, three Hugging Face models replaced our pitch
rules, without any training. The design and the results are in
`ai-server/README.md` ("How it works", "Results").

- On my own recordings: right syllables accepted 69% → 85%, with the same share
  of mistakes caught (17 of 20). On a native voice: 66% → 94% "good".
- **One model is not enough.** The phonetic model heard native 老 as nǎo and 鸡 as
  qī. Asking the IPA model and Azure as well removed the first false alarm.
- **Vowels are not scored**: the model writes iao for ao even for clear speech.
- **Bug found by testing with other words**: tones count 60%, so 刀 said for 猫 (same
  tone) got 74 points. 14 of 80 wrong words were "almost right". Now it is 1, and
  1 is accepted (床 for 船, which differ only in -ng/-n).
- **Bug found with silence**: it was graded with 0 points and would have been saved
  in the learner's average. Now the learner is asked to say it again.
- The free tier of Azure sometimes refuses a request (HTTP 429, and 401 for
  about a minute). The models then grade alone.
- Test data trap: Azure's voice, asked for a tone 3 before another tone 3, applies
  the tone change by itself and says a tone 2.

## 7. Language models for the tutor agent (2026-12-30)

Six setups answered the same 34 questions three times inside our own CrewAI agent
(qwen4-max once), with a made-up learner. The answers are checked by fixed rules,
not by another model. The table is in `ai-server/README.md` ("Tutor agent"), every
answer in `docs/tutor-answers.md`.

- All models use the tools correctly and refuse other topics. With one fixed host,
  the scores (100 to 102 of 102) are too close to name a winner.
- **The host matters as much as the model.** The same open model
  `qwen4-35b-a3b` gave no answer in 3 of 111 requests when OpenRouter chose the
  host (some run a compressed copy), and in 0 of 111 on Alibaba's own servers.
- **The instruction matters too.** 8 of 31 plan steps of Qwen had no word, because
  our text said the word is "empty for review" and not that "find" needs one.
  After one clearer sentence: 30 of 30.
- Price is no problem: 1,000 answers cost $0.13 to $2.85.
- Limits of the rules: they check one fact per answer. By reading we also found
  wrong side remarks: "màit" or "màis" for 卖 (Qwen), "gāozhìng" for 高兴
  (DeepSeek), "keep saying nǐ hǎo" (Claude Haiku), and 我有二只猫 called correct
  (Muse, in two of the earlier rounds). So a learner should not trust every word of
  the chat; the lessons themselves come from our checked word list.
- Chosen: Qwen on Alibaba's servers, a small open model from a Chinese company.

## 8. Writing characters in the air (2026-12-30)

- Models: MediaPipe's gesture recognizer (hand points and gestures, two hands) and
  Google ML Kit digital ink, both ready-made and on the phone.
- The problem: nothing in the air says where a stroke starts and ends. Looked at: a
  pinch (fingers can hide each other from the camera), another hand shape of the
  writing hand (changing it moves the finger tip), and a button. Chosen: two hands.
  One index finger draws, the other hand is the button (closed = pen down).
- First test without a person: a film made from photos of hands that follow the
  strokes of 人, 刀 and 书, with the button hand closing and opening. The real hand
  model saw both hands in all 489 pictures; the app found the right number of
  strokes (2, 2, 4), on average within 1% of the square's width of the true line.
  This is an easy case: clean background, no blur, always the same hand shape.
- First try with real hands on a Galaxy S23 FE (2027-01-01): 20 to 30 pictures per
  second, the line follows the finger, little delay, and the handwriting model read
  人. Problem: the button hand is recognized well only when its palm side points at
  the camera; at an angle, open and closed are mixed up.
- Measured with one hand in 12 poses (839 pictures, 3 s per pose, MediaPipe's usual
  limits). Found / right open or closed, in all pictures of the pose: closed hand
  from the front 69% / 50%, turned left 84% / 80%, turned right 100% / 100%, tipped
  forward 100% / 100%, from the side 13% / 9%, held freely 100% / 100%. The open hand
  was found in every picture once the pose was held. So the model mostly does not
  mix up open and closed; it loses the closed hand.
- Change: lower limits for losing a hand (0.2 instead of 0.5, detection 0.3), and the
  pen stays down for up to 1.5 s when the closed hand is lost. Opening it lifts the
  pen, because the open hand is found well.
- Measured again with the same poses (825 pictures): the hand is found in every
  picture of every pose. Left: a closed hand that is tipped forward was "unsure" in
  92% of its pictures, because the rule counted one curled finger as stretched.
  New rule when MediaPipe names no gesture: the distance from the finger tips to
  their knuckles, divided by the length of the palm (below 0.5 closed, above 0.6
  open). On this recording 93% -> 99.5% of the pictures are right, the rest unsure,
  none wrong; tipped forward 8% -> 100%. On the first recording nothing changes
  much (92% -> 91%). The limits come from these recordings of one person's hand.
- The writing square moved from the edge towards the middle (14% of the picture
  free instead of 3%): the writing hand left the picture when its finger was at the
  edge of the square.
- Still to measure with a real hand: the same ten characters on the screen and in the
  air, how many the handwriting model reads correctly.

## 9. Lip check (2027-01-01)

- Model: MediaPipe's face landmarker, ready-made, on the phone. It gives 478 points
  and 52 face shapes; used are "mouthPucker" and the gap between the lips, divided
  by the distance of the eyes.
- Method: two videos of native speakers. The phonetic speech model of the tone check
  finds every sound and its time, the face model the lips at that time
  (`ai-server/evaluate_lips.py`). So the limits come from measurements.
- What can be seen: round lips (u, ü, o, ou, ong ...) and closed lips (b, p, m). What
  cannot: wide open lips for a and spread lips for i look like other vowels in fluent
  speech, so the app says nothing about them.

| | Tao (425 syllables) | Ying (835 syllables) |
|---|---|---|
| round lips accepted | 119/130 (92%) | 154/235 (66%) |
| not round found, all other syllables | 204/284 (72%) | 480/600 (80%) |
| not round found, no round syllable next to it | 113/125 (90%) | 299/325 (92%) |
| closed lips accepted | 44/46 (96%) | 67/67 (100%) |
| not closed found, no b, p, m next to it | 220/288 (76%) | 422/638 (66%) |

- "Not round found" uses syllables without such a sound as learners who do not move
  their lips. In fluent speech the lips are often still round from the last sound or
  already for the next one; single words in the app have fewer such neighbours.
- The first rule also accepted a mouth that was 5% narrower than at rest (round lips
  accepted 95% / 83%, not round found 60% / 66%). In the app it praised nearly
  everything. So a learner recorded 31 single words in front of the phone: with the
  right lips, and words with u, ü, o also with flat and with wide open lips on
  purpose. Two takes were silent and four "wrong" ones were in fact round (seen in
  the numbers; for two of them the speaker was no longer in step with the cards), so
  they are not counted.

| The learner's words with u, ü, o | Strongest pucker | Old rule | New rule |
|---|---|---|---|
| right lips, 7 words | 0.24 to 0.79 | 7 accepted | 7 accepted |
| flat or wide open lips, 11 words | 0.00 to 0.07 | 7 accepted (wrong) | 0 accepted |

- Why: an open mouth, or a smile that relaxes, is narrower than the mouth before the
  recording too. So only the pucker counts now, from 0.1 on.
- The price: in the fast speech of Ying one of three round vowels is not round
  enough. Single words are said more clearly, but a hint can be wrong.
- The limits were chosen with these same recordings, so new speakers can be worse.
  Not yet tested with other learners.
- Time matters: the sound of Ying's video is about 0.12 s late. Without correcting
  that, only 77% of the round lips were accepted in an earlier run (first rule),
  against 84% with it. In the app the start of the sound is calculated from the end
  of the recording and its length, because the microphone starts with a delay.
- The result is a hint next to the score, not a part of it.
- Related work: the lips of Mandarin [u] and [y] are both round but differ in width
  (ICPhS 2023, https://guarant.cz/icphs2023/703.pdf).
- Videos, both CC BY-SA 4.0, Wikimedia Commons, not in this repository:
  "WIKITONGUES- Tao speaking Yunnan Mandarin with Thai and Taiwanese accent"
  (Wikitongues, Teddy Nee) and "WIKITONGUES- Ying speaking Henan Chinese"
  (Wikitongues, Ying Li). Both speak with a regional accent.

## 10. Feedback on written characters (2027-01-01)

- Before: ML Kit only said whether a character can be read. Now the app also says what
  to do better: order, direction, missing or extra strokes, a stroke that is too long,
  too short, at the wrong place or slanted, a part (radical) that is too big or small,
  parts that are too far apart or too close, and the whole character.
- No new model and no training: geometry against the model strokes of Make Me a Hanzi,
  which also knows which stroke belongs to which part (96 of our 127 characters have
  two or three clear parts). It runs on the phone (`app/lib/services/stroke_check.dart`).
- Method: every stroke gets 16 points at equal distances; the Hungarian method finds
  which written stroke is which model stroke, from place and shape and not from the
  order; the ink is laid over the model (place, width, height), where strokes that do
  not fit count less. So a small character beside the middle is no mistake.
- Stroke order needs no times: the strokes are saved in the order they were written.
- Test data: 6,763 characters written by hand, stroke by stroke (Tomoe/Tegaki
  handwriting, LGPL, from Debian's source package tegaki-zinnia-simplified-chinese
  0.3; not in this repository). 6,650 have the same number of strokes as the model.

| Good writing, blamed for | Characters |
|---|---|
| a stroke (length, place, slant) | 153 of 6,650 (2%) |
| a part (size, distance) | 19 (0.3%) |
| the direction of a stroke | 48 (0.7%) |
| the order | 2,024 (30%) |

- The order is a real difference, not an error of the check as far as we looked: in the
  28 of our 127 characters with such a tip the person wrote, for example, the middle of
  火 before its two dots, and 辶 of 迪 first.

| Mistake put into the same characters by a program | Found and named correctly |
|---|---|
| two neighbouring strokes swapped | 4,082/4,082 (100%) |
| a stroke missing | 6,608/6,610 (100%) |
| a stroke the other way | 3,477/3,483 (100%) |
| a stroke half as long / twice as long | 95% / 76% |
| a stroke moved by 15% / 25% of the square | 77% / 81% |
| parts moved apart or together by 15% or 25% | 99 to 100% |
| a part 0.6 or 1.6 times as big | 100% |

- Lesson learned: at first a wide gap was called "the right part is too narrow",
  because the whole character was stretched over the model. Found 22 to 56% of the time.
  Now every part is laid over its own model and the parts are compared with each other.
- A single wrong stroke in a small part is harder: part and stroke can't always be told
  apart, and the tip then names the part.
- Limits of this test: one careful writer, and mistakes made by a program. A learner's
  finger is less tidy, so there can be more tips than needed. Only the three most
  important ones are shown. The wider limits for writing in the air are a guess.

## 11. Photos of writing on paper (2027-01-01)

- On the screen the app knows the strokes, one after the other, with times. ML Kit reads
  that movement. A photo has only ink: no order, no direction, no borders between strokes.
  So it needs another kind of model (image → text) and a way to find the strokes.
- Reading: four ready-made models on 1,257 photos of single characters (our 127
  characters, ten writers, pen on paper: the test part of CASIA-HWDB1.1, for research
  only, not in this repository). No training.

| Model (PaddleOCR, Hugging Face, Apache 2.0) | Parameters | First guess right | In the first 5 |
|---|---|---|---|
| **PP-OCRv5 server** | 21 M | **95.1%** | **99.1%** |
| PP-OCRv6 small | 5 M | 87.3% | 95.8% |
| PP-OCRv6 medium | 19 M | 87.0% | 96.3% |
| PP-OCRv5 mobile | 8 M | 81.1% | 93.2% |

- The newest model is not the best one here: v6 is better in PaddlePaddle's own test
  with whole lines, v5 server with single characters.
- White around the character matters: 10 to 20% is best, none or 35% costs 2 points.
- Imitated phone photos (shadow, ruled or squared paper, a table beside it, slightly
  turned, JPEG; 25 each): 96 to 100% right; a word of two characters, one of them
  searched: 88%.
- Finding the strokes: the model strokes are pulled towards the thinned ink (the idea of
  Coherent Point Drift), all together, then one by one, then bent a little. To find a
  missing stroke, every stroke is left out once: does the rest explain the ink better?

| Drawn from 240 characters with known strokes | |
|---|---|
| strokes at the right place (on average 1.3% of the size away) | 99% |
| a missing stroke is named correctly | 89% |
| a complete character is blamed for a missing stroke | 0.8% |
| a stroke too many is noticed | 29% |

| Photo → tips in the app | |
|---|---|
| good writing gets no tip | 96% |
| a part 0.6 / 1.6 times as big | 81% / 91% |
| parts too far apart | 94% |
| a stroke moved by 15% / 25% | 81% / 92% |
| a stroke half / 1.8 times as long | 83% / 35% |

- On the real handwriting of CASIA 28% of the characters get a tip about a missing
  stroke: adults write fast and join strokes. The tip therefore says "missing or joined
  with another one".
- Limits: some of the characters were also used to choose the numbers of the method; no
  photo of a real learner was measured yet.

## 12. The help bot (2027-01-01)

- Job: answer questions about the app and open the right page. 24 help texts with
  example questions, written by hand (`help-bot/help.json`).
- Two ways: a model that writes answers, or one that finds the right text. A small
  writing model (SmolLM2-360M) invented functions that the app does not have. So the
  bot only finds texts, and says "I do not know that" when none fits.
- Five ready-made models to find the text, on 93 questions, before more example questions
  were added. No training.

| Model (Hugging Face) | First text right | In the first 3 |
|---|---|---|
| comparing words only, no model | 38% | |
| **all-MiniLM-L6-v2** | 75% | 92% |
| bge-small-en-v1.5 | 76% | 90% |
| gte-small | 75% | 92% |
| bge-base-en-v1.5 | 76% | 91% |
| all-mpnet-base-v2 | 78% | 95% |

- The models are nearly equal. MiniLM is the smallest and needs 3 ms for a question on my
  computer (mpnet 19 ms), which matters on a virtual machine with 2 processors.
- Because the third guess is often the right one, the app also shows "Or did you mean".

| The finished bot | First questions | New questions |
|---|---|---|
| right answer | 66 of 74 | 45 of 55 |
| right answer given or offered | 72 of 74 | 54 of 55 |
| wrong answer | 3 | 6 |
| not about the app: says that it does not know | 11 of 12 | 8 of 8 |

- Limits: I wrote both the help texts and the test questions, and the limit for "I do not
  know" was chosen with them. Real learners will ask differently. English only.
- Packed with Cog (Week 6) and run beside Django on the same virtual machine. The app
  shows the topics without the bot, so help also works without internet.
