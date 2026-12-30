# Phone benchmark

How good and how fast are the photo models on a real phone? A small Android app
(Kotlin) runs them, and `run.py` on the PC starts it over USB and scores the
answers exactly like `ai-server/compare_models.py`. It uses the detector of the
HanziDay app itself (`PhotoDetector.kt`), not a copy.

Results on a Samsung Galaxy S23 FE (Exynos 2200, Android 15), 2026-12-30:

| Model | Runs on | First word right | In the 3 words | Time per photo |
|---|---|---|---|---|
| **RT-DETRv2 (used)** | **phone** | **66%** | **88%** | **0.5 to 0.6 s** |
| RT-DETRv2 | PC (RTX 4070), over Wi-Fi | 66% | 88% | 0.22 s, but at times 1.1 s or more |
| EfficientDet-Lite0 (MediaPipe) | phone | 62% | 79% | 0.05 to 0.06 s |
| EfficientDet-Lite0 (MediaPipe) | PC, over Wi-Fi | 62% | 79% | 0.14 s |

Accuracy: 311 photos (for the PC from `compare_models.py`). Time: the median of
40 photos in the size the app uses (1600 pixels), from the JPEG file to the words;
each phone row was measured at least twice. When RT-DETRv2 worked through all 311
photos without a break, it slowed down to 0.7 s.

Other ways to run RT-DETRv2 on this phone (one run each, NNAPI two):

| 16-bit file, processor, 4 threads | 2 threads | 6 threads | NNAPI | XNNPACK | 32-bit file |
|---|---|---|---|---|---|
| **0.51 to 0.61 s** | 0.82 s | 0.80 s | 0.52 to 0.62 s | 1.29 s | 0.64 s |

## Run it

1. Put `model_fp16.onnx` (and `model.onnx`) of
   [onnx-community/rtdetr_v2_r18vd-ONNX](https://huggingface.co/onnx-community/rtdetr_v2_r18vd-ONNX)
   into `results/models/`. The MediaPipe models and the photos come from
   `ai-server/` (`download_models.py`, `compare_models.py`).
2. Build with Gradle 9.5: `gradle :app:assembleRelease`
3. Connect the phone with USB debugging:

```powershell
..\ai-server\.venv\Scripts\python.exe run.py rtdetr mediapipe
..\ai-server\.venv\Scripts\python.exe run.py --all-photos rtdetr mediapipe
..\ai-server\.venv\Scripts\python.exe run.py "pc=http://192.168.1.39:5000/api/recognize?model=rtdetr_v2_r18"
```
