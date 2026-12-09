# Phase 2 pretrained audio compatibility

The demo uses [Bookbot Distil AST AudioSet](https://huggingface.co/bookbot/distil-ast-audioset),
Apache-2.0, pinned to revision
`ee34abb1b013c2692980a7805eaa90750537055e`. The checkpoint uses six AST
transformer layers, hidden size 768, and a 527-class AudioSet head. The
Safetensors file contains 44.1 million parameters and is approximately 176 MB.
The publisher's training code uses binary cross-entropy on independent
class logits, and the inference pipeline applies sigmoid independently to
each model logit. The default 0.5 threshold is a demo setting. The scores
and threshold have yet to be validated on a representative instrument set.

The checkpoint's AST feature extractor expects 16 kHz mono audio. It calculates
128-bin log-Mel filter banks, right-pads or truncates them to 1,024 frames,
and normalizes with the checkpoint's mean of −4.2677393 and standard
deviation of 4.5689974. The CLI analyzes the first 10.24 seconds at most.
[Configuration](https://huggingface.co/bookbot/distil-ast-audioset/blob/ee34abb1b013c2692980a7805eaa90750537055e/config.json)
· [Preprocessor](https://huggingface.co/bookbot/distil-ast-audioset/blob/ee34abb1b013c2692980a7805eaa90750537055e/preprocessor_config.json)
· [Multi-label training code](https://huggingface.co/bookbot/distil-ast-audioset/blob/ee34abb1b013c2692980a7805eaa90750537055e/run_distil_audio_multilabel_classification.py)

| Target | Direct AudioSet label |
| --- | --- |
| Sitar | 148 · `Sitar` |
| Tabla | 170 · `Tabla` |
| Veena | Unsupported |
| Sarod | Unsupported |
| Bansuri | Unsupported |
| Mridangam | Unsupported |
| Harmonium | Unsupported |
| Tanpura | Unsupported |
| Nadaswaram | Unsupported |
| Shehnai | Unsupported |
| Santoor | Unsupported |
| Violin | 191 · `Violin, fiddle` |

[MIT full AST](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593)
and [PANNs CNN14 AudioSet](https://huggingface.co/litert-community/PANNs-CNN14-AudioSet-LiteRT/blob/61f8a2714e201163198e8a6dcecad5bb76b3575a/audioset_labels.txt)
offer the same three direct matches. Distil AST uses the smaller AST
checkpoint for the CPU demo. Broad labels such as `Flute` and `Organ`
appear only as raw AudioSet predictions when ranked in the top K.

## Local environment

Windows x64 with Python 3.13.3, an Intel Core i5-13450HX (10 cores,
16 logical processors), and 15.69 GiB of reported physical RAM. Windows
also detected Intel UHD Graphics and an NVIDIA GeForce RTX 3050 Laptop GPU.
`nvidia-smi` confirmed 6,144 MiB VRAM and driver 610.74. The demo uses the
CPU build of PyTorch.

Verified installed versions in `.venv` were PyTorch 2.15.0+cpu,
Transformers 4.57.6, Librosa 0.11.0, NumPy 2.5.5, SoundFile 0.13.1,
and Hugging Face Hub 0.36.2. CUDA inference was outside this CPU run.

## Verification recordings

Sample files are stored locally under `data/demo/`. Preprocessing
downmixes and resamples in memory, and analyzes at most the opening
10.24 seconds.

- `violin.ogg` is Clngre's open-string recording, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). [Source recording](https://commons.wikimedia.org/wiki/File:Violin_open_string.ogg)
- `sitar.ogg` is Sanath311's sitar recording, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). [Source recording](https://commons.wikimedia.org/wiki/File:Sitar_clipping.ogg)
- `sitar-tabla.oga` was recorded by Arunasank and features Ashok Ayengar on sitar and an unidentified tabla performer, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [Source recording](https://commons.wikimedia.org/wiki/File:Sitar_and_tabla_rendition_-_Freedom_Jam,_2015.oga)
- `rain.ogg` is ジダネ's rain recording, released into the public domain. [Source recording](https://commons.wikimedia.org/wiki/File:Rain.ogg)
- `jazz-violin.ogg` is VWD's jazz violin solo, released into the public domain. [Source recording](https://commons.wikimedia.org/wiki/File:00_Jazz_Violin_Solo.ogg)
- `tabla-loop.mp3` is the published MP3 preview of MieliTietty's processed tabla loop, [CC0](https://creativecommons.org/publicdomain/zero/1.0/). [Source recording](https://freesound.org/people/MieliTietty/sounds/536056/)

## Measured CPU results

The CLI processed these four recordings in one process with the default
threshold of 0.5. Scores are raw sigmoid outputs rounded to four decimals.
The five ranked labels use the original vocabulary. Total time includes
model loading, decoding, preprocessing, the forward pass, and ranking.

| Recording | Ranked AudioSet outputs | Instrument result | Forward | Total |
| --- | --- | --- | ---: | ---: |
| Violin open string | Music 0.7847 · Musical instrument 0.4877 · Wind instrument, woodwind instrument 0.3395 · Harmonica 0.2231 · Accordion 0.0774 | Unknown | 534 ms | 32,562 ms |
| Sitar clipping | Music 0.9441 · Sitar 0.9152 · Musical instrument 0.7057 · Plucked string instrument 0.6276 · Zither 0.2292 | Sitar 0.9152 | 480 ms | 553 ms |
| Freedom Jam sitar and tabla | Music 0.7351 · Musical instrument 0.3443 · Sitar 0.2511 · Bowed string instrument 0.1569 · Speech 0.1223 | Unknown | 478 ms | 540 ms |
| Rain | Pink noise 0.5191 · Waterfall 0.5025 · Stream 0.2907 · Waves, surf 0.2010 · Ocean 0.1953 | Unknown | 477 ms | 532 ms |

The first call spent 2.60 seconds loading the model and 29.43 seconds in
the first preprocessing call. Subsequent clips reused the model and
preprocessed in 55–72 ms. Timings exclude Python startup and module imports.
Transformers emitted a warning about an empty Mel filter in its built-in NumPy
feature extractor. All four forward passes returned finite scores.

Offline follow-up runs gave these results at the same threshold. The
`Violin, fiddle` score was 0.0511 for the open-string sample, and the
`Tabla` score was 0.0063 for the Freedom Jam sample's opening window.

| Recording | Ranked AudioSet outputs | Target score and result | Forward | Total |
| --- | --- | --- | ---: | ---: |
| Jazz violin solo | Music 0.7747 · Orchestra 0.2353 · Musical instrument 0.2119 · Clarinet 0.1537 · Jazz 0.1404 | Violin, fiddle 0.1114 · unknown | 606 ms | 2,346 ms |
| Tabla loop | Music 0.8248 · Percussion 0.2491 · Musical instrument 0.1620 · Drum 0.1332 · Wood block 0.0621 | Tabla 0.0027 · unknown | 527 ms | 597 ms |

Sitar was the only target detected at 0.5 across these clips. The
recordings are smoke tests. Per-class accuracy remains unmeasured.

## Verification checks

- All 32 existing tests passed with `AUTH_TEST_POSTGRES=1` in 8.46 seconds after dependency installation.
- `pip check` found no broken requirements.
- Offline checks confirmed model reuse within a process, all 527 labels, sorted bounded sigmoid scores, a supported result independent of top K, and `unknown` for silence and rain.
- Git ignore rules cover the downloaded weights, recordings, generated output, virtual environment, and local secrets.
