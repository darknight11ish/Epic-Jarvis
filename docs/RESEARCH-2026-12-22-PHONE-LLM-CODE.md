# Can Atlas take code from Google's phone-AI projects? (research, 2026-12-22)

Research only. No code changed, no devices touched. Web pages were read through a fetching helper; repo facts are from `origin/main`.

## Short answer

- **Yes, legally.** AI Edge Gallery and LiteRT-LM are Apache 2.0.
- **But the important part is already in Atlas.** It uses LiteRT-LM as a library (`litertlm-android` 0.20.1) beside llama.cpp, with the graphics chip first and the processor if that fails. The manifest entries Google asks for are already there.
- **Little is worth copying.** Use the library's built-in tool calling; don't paste the Gallery app.
- **Skip the Tensor SDK.** It does not fit a sideloaded app.
- **You don't need to convert any model yet.**

## Licences

| Thing | Licence | What you must do |
|---|---|---|
| [AI Edge Gallery](https://github.com/google-ai-edge/gallery) code | Apache 2.0 | Include the licence, keep copyright headers, say which files you changed, carry any NOTICE file (I could not confirm whether there is one) |
| [LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM/blob/main/LICENSE) | Apache 2.0 | Same. Already listed in THIRD-PARTY-NOTICES.txt |
| [Gemma 4](https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm) | Apache 2.0 | Same |
| [FunctionGemma](https://huggingface.co/litert-community/functiongemma-270m-ft-mobile-actions) | [Gemma Terms](https://gemma.ai/resources/terms/), download needs a click-through | Pass on the use rules, include the terms and a notice line, mark changes, follow the prohibited-use policy |
| [LFM2.5](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct) | LFM 1.0 | I did not read the licence text |
| [Tensor SDK](https://developers.google.com/edge/litert/next/tensor_ml_terms) | Google's own terms, not open source | See below |

## What is worth copying

| Piece | Verdict |
|---|---|
| Tool calling | **Library.** Mark Kotlin functions `@Tool`, pass them in `ConversationConfig` ([guide](https://developers.google.com/edge/litert-lm/android)). Turn automatic calling **off** (`automaticToolCalling = false`) so Atlas checks each call first. |
| Gallery "Mobile Actions" | **Read it, don't copy it.** The [tools file](https://raw.githubusercontent.com/google-ai-edge/gallery/main/Android/src/app/src/main/java/com/google/ai/edge/gallery/customtasks/mobileactions/MobileActionsTools.kt) is small and clean, but the files read run actions with no confirmation and tell the model "success" before knowing. Both are wrong for Atlas. It has no timer or alarm tool either. |
| Gallery app as a whole | **No.** Its build includes Firebase Analytics and Messaging ([build file](https://github.com/google-ai-edge/gallery/blob/main/Android/src/app/build.gradle.kts)). I did not check whether they run. |
| Graphics chip (GPU) | **Already have it** through the library. |
| NPU (the AI chip) | **Not now.** See below. |
| Benchmarking | Atlas has its own (`localai/LocalAiBenchmark.kt`). I did not read the Gallery's. |

## NPU paths

**OnePlus (Snapdragon 8+ Gen 1).** Google [lists the chip](https://developers.google.com/edge/litert/next/qualcomm) for LiteRT in general, but its [ready-made LLM files](https://developers.google.com/edge/litert/next/litert_lm_npu) do not include it. You would compile your own and add Qualcomm's runtime files, whose licence I did not find. llama.cpp's graphics path lists this chip's GPU as ["expected", not tested](https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md), and Atlas's build leaves GPU backends off.

**Pixel 11 (Tensor G6), Tensor SDK.**
- Ready-made G6 files exist for Gemma 4 E2B and Gemma 3 1B ([list](https://developers.google.com/edge/litert/next/litert_lm_npu)).
- The SDK is a Beta with a [sign-up form](https://services.google.com/fb/forms/tensor_ml_sdk_experimental_access/) (name, company, job role, work email, Google Cloud project ID). No approval time or rules for who gets in are stated.
- Every documented way to ship it is **through Google Play** ([NPU page](https://developers.google.com/edge/litert/next/npu), [blog](https://developers.googleblog.com/google-tensor-sdk-beta-with-litert/)). Atlas is never on Play. Sideloading is **not documented**: not proven impossible, not proven to work.
- The [terms](https://developers.google.com/edge/litert/next/tensor_ml_terms) restrict redistributing the SDK (your APK is published on GitHub) and say you may **not publish performance data** about Tensor. Speed results committed to a public repo could break that.

**Pixel 11, another door: Gemini Nano.** Google's [ML Kit Prompt API](https://developers.google.com/ml-kit/genai/prompt/android) lists Pixel 11 (not the older OnePlus phones). It uses the model already on the phone, so nothing to convert or ship.
- Core text generation is released; tool calling is marked Experimental.
- Text stays on the phone, but [usage metrics go to Google](https://developers.google.com/ml-kit/terms).
- Only works while the app is on screen, has usage limits, and not with an unlocked bootloader.
- Whether a sideloaded app is accepted is not stated. It is closed Google code, and there are extra GenAI terms I did not read.

## Converting your own model

- Tool: `litert-torch export_hf` ([guide](https://developers.google.com/edge/litert/conversion/pytorch/genai)). Listed families: Gemma 3/3n/4, Llama, Mistral, Qwen 2/2.5/3, SmolLM 3. LFM is not on that list (ready-made LFM files do exist).
- Ordinary phone files: I found no stated computer requirements.
- For Tensor G6: Google's [example](https://codelabs.developers.google.com/codelabs/medgemma2-e4b-google-tensor) (a 4B-size model) needs Linux, about 160 GB of RAM plus swap, 150 GB of disk, several hours, and Beta approval.
- **Worth it?** No. Ready-made files cover your choices. It only pays off later, if you train a tiny model on your own four tools.

## Which model and runtime

| Phone | Try first | Also try |
|---|---|---|
| OnePlus, 8 GB | LFM2.5-1.2B (GGUF, llama.cpp, processor) | Gemma 4 E2B (LiteRT-LM), processor vs graphics chip |
| Pixel 11 | Gemma 4 E2B (LiteRT-LM, graphics chip) | Gemini Nano, only if you accept the metrics |

These are **starting guesses**. No page read gives speeds for either of your phones.
- Gemma 4 E2B: 2.6 GB file; on a much newer Samsung S26 Ultra, 47 (processor) and 52 (graphics) words-pieces per second, about 1.7 GB memory on processor ([Google's card](https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm)).
- LFM2.5-1.2B: 70 per second, 719 MB, on a Galaxy S25 Ultra processor ([maker's card](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct)).
- FunctionGemma: 289 MB, 154 per second on an S25 Ultra ([card](https://huggingface.co/litert-community/functiongemma-270m-ft-mobile-actions)). Speed says nothing about accuracy. Google [claims 58% to 85%](https://blog.google/technology/developers/functiongemma/) after special training.

All of these are the makers' own numbers. None were repeated independently.

## Recommendations, ranked

1. **Keep fixed rules in charge of timer, alarm and note** (`offline/PhoneTools.kt`, already working, no model). "Save for PC" already exists as the waiting list. No licence or download cost.
2. **If you want the model to understand looser wording:** let it have just those tools through LiteRT-LM, only when the rules don't match, with automatic calling off and a "Set a 10 minute timer? Yes / No" tap. Atlas's code, checked by Atlas's rules. Test with about 50 spoken-style requests before trusting it.
3. **Measure your two phones** with the two models each, using the speed test you already have. Do this before any GPU or NPU work.
4. **Don't join the Tensor Beta or convert models now.** Look again if Google documents sideloading.
5. **Optional, later:** a small Gemini Nano trial on the Pixel 11, only after you decide the usage metrics are acceptable.

## Follow-up noticed

The 2026-12-19 decision says the LiteRT-LM package's Android permissions "must be checked" before merging (no new permission or telemetry). I found no record that this was done. Worth one look at the built APK's manifest.
