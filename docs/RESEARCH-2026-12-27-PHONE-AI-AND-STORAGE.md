# The phone's own AI: hardware, balance with the PC, and storage (research, 2026-12-27)

Research only. Web pages were read through a fetching helper. It builds on
`RESEARCH-2026-12-22-PHONE-LLM-CODE.md`; only what matters for a choice is here.

## Can Atlas use the Pixel 11's AI hardware?

| Part | Today | Notes |
|---|---|---|
| Graphics chip | **Already used** for Google's Gemma model (LiteRT-LM tries it first) | Speed on the Pixel 11 is not measured |
| AI chip (Tensor G6 TPU) | No | Google lists a Gemma 4 E2B build for G6 ([NPU page](https://developers.google.com/edge/litert/next/litert_lm_npu)). The toolkit is a Beta whose [terms](https://developers.google.com/edge/litert/next/tensor_ml_terms) forbid passing it on and publishing performance data. A [GitHub issue](https://github.com/google-ai-edge/LiteRT/issues/11250) suggests the runtime can ship in an ordinary app; not tried |
| Gemini Nano | No | [ML Kit Prompt API](https://developers.google.com/ml-kit/genai) lists Pixel 11. Runs on the phone, only while the app is on screen, has a battery quota, and [sends usage metrics to Google](https://developers.google.com/ml-kit/terms) |

The older OnePlus (Snapdragon 8+ Gen 1) has no ready-made model file for its AI chip.

## Phone and PC together

- **Today:** the PC answers. The phone answers when the PC can't be reached, and can
  give a quick labelled answer while the PC is slow (off by default).
- **Could move to the phone:** rewording, explaining, summarising text the owner pastes
  or shares, sorting notifications into a digest.
- **Should stay with the PC:** email, files, memory, anything needing an approval card,
  live facts (news, prices, times), and health or money facts.

## What Atlas knows about the phone today

Total memory (a model may plan to use 45%), processor cores (up to 4 threads), the
processor features for the faster engine build, free space before a download or import,
a low-memory warning, and heat and battery saver (quick answers only). It does not read
the chip's name, the graphics or AI chip, or what is using storage.

## An opt-in storage manager (not built)

| Level | What it does | What Android needs |
|---|---|---|
| Look only | Total and free space, what Atlas's own files use, delete Atlas's own files | Nothing new. Per-app sizes need Usage access ([StorageStatsManager](https://developer.android.com/reference/android/app/usage/StorageStatsManager)) |
| Clean up | Suggest big photos, videos and apps | Media permission; Android shows its own confirm box for [trash or delete](https://developer.android.com/training/data-storage/use-cases), and its own screen to uninstall |
| All files | A file manager over shared storage | [All files access](https://developer.android.com/training/data-storage/manage-all-files), switched on by the owner in Settings. Still no access to other apps' private data |

No level can silently clear another app's private data or cache.
