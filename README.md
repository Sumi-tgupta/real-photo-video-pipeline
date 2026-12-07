# Real-photo documentary video pipeline

Audio -> transcript -> scenes -> **real** Wikimedia Commons photos (license-safe) -> Manim render on GitHub Actions.

## Flow
| step | who | what |
|---|---|---|
| 0 | tum | `audio/Unit3_Complete_Audiobook.mp3` (etc.) repo mein upload |
| 1 | Actions `1-prepare` | faster-whisper transcript + scenes -> `work/unitN/scenes_draft.txt` |
| 2 | Claude | scenes padhke `work/unitN/annotations.json` (queries + kind + year) likhta hai |
| 3 | Actions `2-search` | Commons search (bitmap, PD/CC0/CC BY/CC BY-SA, >=1000px) -> `candidates.txt` |
| 4 | Claude | titles verify -> `approved.json` + `skip.json` (galat match skip, nayi query) |
| 5 | Actions `3-render` | Ken Burns photos / kinetic text, mp4 + `credits_unitN.txt` + report -> Release |

Photo na mile (ya abstract scene) -> kinetic text (words voice ke saath jalte hain) + animated rings. Text card nahi.
Person photo: sirf public figure, aur photo ka saal scene ke saal se `YEAR_TOL` ke andar.
Background `#010127`, accent gold.
