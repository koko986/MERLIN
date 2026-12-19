# MERLIN conversation measurements

Tests ran on the target Windows laptop with local Ollama and Nara Mini. Each model received eight English, eight Burmese, and eight mixed-language prompts. The first prompt of each run is shown separately. “First run” means the first turn of the benchmark process. Ollama may already have had model weights in memory.

## Generation and synthesis

Times are seconds. First text was measured at the model callback. Audio ready was measured at completion of the first playable WAV. These timings start after transcript submission. The separate browser test measures the additional recognition and playback stages.

| Qwen 4B build | First text | First audio ready | Completed text |
|---|---:|---:|---:|
| Previous, first turn | 6.71 | 16.39 | 6.71 |
| Updated, first turn | 0.60 | 8.18 | 1.87 |
| Previous, median of next 23 | 5.98 | 15.68 | 5.98 |
| Updated, median of next 23 | 0.25 | 4.29 | 6.47 |

For warmed English, Burmese and mixed prompts respectively, median audio-ready times changed from 14.92, 17.66 and 16.48 to 3.04, 4.61 and 5.87 seconds. Ollama sampling and background work can affect individual timings. In particular, some baseline samples overlapped voice audition work.

## Local conversation checks

The production React UI ran in headless Edge with external requests blocked. It processed synthetic microphone frames using the real local listener, Raj, Qwen, and Ko Banyar. A typed translation request returned English with zero audio playback events. The first spoken math answer was 84 and the unprompted follow-up was 96. A synthetic wake phrase during playback started a third turn. The answer to that turn was Paris. Settings recorded 3.1 seconds from end of speech to browser playback. The test renderer was muted, so this measures digital playback onset, without room or loudspeaker latency.

On four reasoning probes, ordinary Qwen got the slow clock, socks, and ticket-cost questions right and failed Burmese time addition. With a larger token budget and an instruction to verify, it got the clock and ticket cost right but failed both the socks and time addition questions. The extra-budget mode is therefore withheld for Qwen. Follow-up probes showed Qwen could use a corrected meeting day and resolve the second of two named browsers. Clarification and natural Burmese phrasing were inconsistent.

## Voice comparison

Ko Banyar and Htet Myat spoke the same Chrome/YouTube prompt in 2.75 and 3.10 seconds respectively. Raj recognized YouTube from both. It transcribed Chrome phonetically and had difficulty with Save As in a second mixed sentence. The spoken text was checked against the English phonemes. Added punctuation, Burmese transliteration, and alternate phoneme grouping did not produce a repeatable improvement across both voices, so none was applied. Recognition is an imperfect pronunciation judge. Use the side-by-side previews for a listening comparison.

The public Next Chapter Ko Banyar reference was 3.50 seconds. Its Burmese script differs from the mixed-language preview, so its duration cannot establish which preset has the more natural rhythm. Ko Banyar remains selected until the user chooses another preset.
