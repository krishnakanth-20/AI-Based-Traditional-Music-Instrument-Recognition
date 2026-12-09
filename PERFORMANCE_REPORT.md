# Phase 10.3 inference performance

## Hardware and software

Windows x64, Python 3.13.3, Intel Core i5-13450HX (10 cores, 16 logical
processors) and 15.69 GiB RAM. Windows detected Intel UHD Graphics and an
NVIDIA GeForce RTX 3050 Laptop GPU with 6,144 MiB VRAM and driver 610.74.
Both benchmarks ran on CPU. PyTorch 2.15.0+cpu reported CUDA unavailable.
The ONNX CPU provider was used with ONNX Runtime 1.32.0 and ONNX 1.23.2.

The FP32 opset 17 export uses the original Bookbot Distil AST AudioSet
classifier, revision `ee34abb1b013c2692980a7805eaa90750537055e`. The
exporter runs the ONNX checker and checks two-example batched logits
against PyTorch. Both engines use the original 16 kHz AST feature extractor,
four-second windows with two-second stride, independent sigmoid scores, and
the existing 0.5 threshold.

## Benchmark method

- Used the first 5, 10, and 30 seconds of VWD's public-domain jazz violin solo. Each excerpt was written to a temporary lossless float WAV at the original sample rate so both engines received identical input. The license, author, and recording sources are in the [compatibility report](docs/pretrained-compatibility.md).
- Ran each backend and duration sequentially in a fresh Python process. Recorded the first request and five warm requests with the same runtime reused. Cold timing includes first decoder discovery and engine initialization. It excludes Python startup, module imports, excerpt creation, downloads, and OS cache clearing.
- End-to-end here means the application's prediction path from private file decode to the final ranked labels and timeline. It excludes client upload, database, broker, and HTTP time. Model-forward time is reported separately.
- Warm p50 and p95 use linear sample percentiles. Five repetitions characterize this local run with limited precision, especially at p95. Reported memory is sampled Python process RSS at 20 ms intervals, excluding child FFmpeg RSS.
- PyTorch used the host's default 10 intra-op threads and one window per forward. ONNX tuning changes the number of intra-op threads, window batch size, and graph optimization while retaining FP32 and the original extractor. Each eligible window is extracted once and features are reused if a running ONNX request needs PyTorch fallback. Request warm-up is represented by the separate first call. [ONNX Runtime threading documentation](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)

## PyTorch baseline and initial ONNX comparison

Times are milliseconds. The initial ONNX configuration used four threads,
four windows per batch and full graph optimization. Positive change means
lower warm end-to-end p50 than PyTorch for the same duration.

| Backend | Audio | Scored windows | Cold end to end | Warm end to end p50 / p95 | Cold forward | Warm forward p50 / p95 | Change vs PyTorch | Cold / warm peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PyTorch | 5 s | 2 | 9,111 | 2,458 / 2,944 | 1,141 | 1,147 / 1,275 | Baseline | 610 / 613 |
| ONNX | 5 s | 2 | 6,550 | 2,351 / 2,597 | 1,517 | 1,282 / 1,354 | +4.3% | 917 / 1,235 |
| PyTorch | 10 s | 4 | 4,912 | 3,781 / 4,074 | 2,446 | 2,356 / 2,571 | Baseline | 615 / 618 |
| ONNX | 10 s | 4 | 6,230 | 3,570 / 3,778 | 2,606 | 2,391 / 2,527 | +5.6% | 1,268 / 1,901 |
| PyTorch | 30 s | 14 | 11,866 | 8,745 / 24,107 | 7,548 | 6,933 / 22,457 | Baseline | 628 / 631 |
| ONNX | 30 s | 14 | 14,013 | 19,688 / 24,190 | 9,752 | 17,279 / 22,759 | −125.1% | 1,910 / 1,942 |

The timing breakdown separates FFmpeg decode (including mono conversion and
resampling) from window preparation, AST feature extraction, and ranking and
timeline postprocessing. Warm numbers are stage medians, which can come from
different runs and need not sum to the end-to-end median.

| Backend | Audio | Decode cold / warm | Window prep warm | AST features cold / warm | Postprocess cold / warm | Engine setup cold |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PyTorch | 5 s | 7,862 / 1,375 | 0.14 | 31 / 38 | 1.5 / 1.3 | 75 |
| ONNX | 5 s | 3,884 / 1,180 | 0.08 | 28 / 21 | 1.3 / 0.7 | 1,120 |
| PyTorch | 10 s | 2,337 / 1,192 | 0.18 | 82 / 101 | 2.2 / 2.1 | 44 |
| ONNX | 10 s | 3,154 / 1,134 | 0.12 | 62 / 66 | 1.3 / 1.1 | 407 |
| PyTorch | 30 s | 3,932 / 1,207 | 0.61 | 339 / 308 | 7.8 / 4.4 | 38 |
| ONNX | 30 s | 3,604 / 1,057 | 0.61 | 269 / 821 | 12.6 / 5.2 | 374 |

## 30-second tuning

Each exploratory setting used three warm requests in a fresh process.
The four-thread, four-window reference above used five. The best result
among the optimized settings was eight threads with four windows per batch.
It was **9.3% faster end to end** than the ten-thread PyTorch baseline median
(7,935 vs. 8,745 ms), with **7.8% lower model-forward latency**
(6,395 vs. 6,933 ms). Batch size one reduced sampled peak RSS from about
1,942 MiB to 921 MiB and makes a memory trade-off available for workers.

| ORT settings | Cold end to end | Warm end to end p50 / p95 | Warm forward p50 / p95 | Cold / warm peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| 2 threads, batch 4, optimized | 16,775 | 13,403 / 13,566 | 11,963 / 12,151 | 1,909 / 1,941 |
| 8 threads, batch 4, optimized | 11,636 | 7,935 / 8,029 | 6,395 / 6,663 | 1,911 / 1,942 |
| 4 threads, batch 1, optimized | 15,215 | 11,930 / 16,918 | 10,289 / 13,999 | 919 / 921 |
| 4 threads, batch 4, optimization off | 14,036 | 10,318 / 10,478 | 8,855 / 8,947 | 1,923 / 1,962 |

The **under-three-second target was not met** on this CPU path. The best
optimized ONNX median forward pass alone exceeded the end-to-end target. It
still had 14 AST windows to score. Decode added roughly a second in warm runs,
and ranking and timeline construction took only milliseconds. Cold decode
and the long-clip p95 varied considerably. Keep results specific to this
machine, clip and run. PyTorch remains the default because the ONNX speedup
depended on tuning and used substantially more memory.

Turning graph optimization off yielded a lower warm median than the noisy
four-thread optimized reference, with almost identical first-request latency
and slightly higher sampled peak RSS. These separate runs cannot isolate the
effect of the graph rewrites from host variation. The fastest measured
configuration had graph optimization enabled. Dynamic quantization was left
out of the measured and supported configurations. All parity claims apply to
the FP32 export. GPU execution and multi-worker throughput were outside the
benchmark.

## FP32 prediction parity

The test requires an absolute probability difference of at most **0.0001**
across all 527 recording-level scores and all three target scores in each
window. It requires exact top-five label order, detection and unknown
decisions, window bounds, merged interval bounds, dominant instrument,
and family membership. The exporter separately checks batched logits
with absolute and relative tolerances of **0.0001**.

| Recording | Shared top-five AudioSet labels in rank order | Shared threshold result | Max absolute score difference |
| --- | --- | --- | ---: |
| Sitar clipping | Sitar, Music, Harpsichord, Musical instrument, Keyboard (musical) | Sitar 0.9354, approximate activity 0–10 s | 0.0000011325 |
| Tabla loop | Music, Percussion, Drum, Musical instrument, Wood block | Unknown | 0.0000005960 |
| Violin open strings | Music, Musical instrument, Wind instrument / woodwind instrument, Harmonica, Accordion | Unknown | 0.0000007302 |
| Freedom Jam sitar and tabla, first 10 s | Music, Violin / fiddle, Musical instrument, Speech, Bowed string instrument | Unknown | 0.0000005364 |
| Rain | Waterfall, Stream, Pink noise, Ocean, Waves / surf | Unknown | 0.0000016093 |

Both engines agreed on all five recordings, including the absent activity
intervals for unknown results. The ensemble sample returned unknown on both
backends. These recordings establish runtime parity for the tested files.
They do not establish instrument accuracy or ensemble recognition.

## Integration verification

The final PostgreSQL-backed regression with `AUTH_TEST_POSTGRES=1`,
`AUDIO_TEST_REAL=1`, and `ONNX_TEST_REAL=1` returned **70 passed, 1 skipped
in 119.74 s**. The real-audio Celery test with an in-memory broker produced a
sitar score of **0.9354** on both backends. The worker reported 3,862.2 ms on
PyTorch and 4,833.3 ms on ONNX with its default settings. These are single
worker smoke checks on a different clip from the repeated benchmark above.
Live Redis remains unverified, and the existing Transformers empty Mel-filter
warning was emitted even though predictions and parity passed.

The frontend production build passed in 3.32 s. `pip check` found no
broken requirements. Alembic remained at `0006_prediction_jobs (head)`
with no schema drift. Git ignore rules cover the 176,420,769-byte ONNX file
and local benchmark outputs.
