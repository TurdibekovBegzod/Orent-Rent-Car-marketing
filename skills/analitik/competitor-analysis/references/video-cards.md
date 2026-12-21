# Watching Reels: one card per video, one table for all

Use this when the task is "what works in their videos", "eng yaxshi videolari", "har biridan 3 ta" or a video report. The same way for competitors and for the client's own videos.

## 1. Which videos
- Per account: the 3 Reels with the most organic views in the window. Leave out the `paid_reach_likely` posts, and any post whose public like count in `video_watch` is 3+ times the discovery likes. Say the window out loud. An account with fewer Reels: say so and show what exists.
- When the client is compared: the client's own 3 best Reels from the same window (`instagram_insights`), with the same card and the same marks.
- Views, likes and the date come from discovery or insights. `video_watch` metadata only gives the public count.

## 2. Watch every one: picture and voice
Call `video_watch(url, analysis: "basic")` for each video, with transcription on (the default). Never pass `transcribe: false`: the hook is often only spoken. Use `analysis: "deep"` only when the editing is the question.
- **The first second.** `first_second_frame` (also frames #1–2 on the first contact sheet) is what a scroller decides on. Write:
  - the on-screen text exactly, in quotes, in its own language (with a short translation in brackets if it isn't the client's language);
  - who or what is in the frame;
  - the first sentence of the transcript, which is what is heard at that moment.
- **What happens.** Read every contact sheet in order. Write the story in 1–2 sentences, facts only.
- **Numbers on screen.** Say exactly what a number on screen is: a rental price, the cost of a full tank, a deposit, a counter. Read it; never assume "narx ekranda".
- **The voice.**
  - Uzbek, Russian and Kazakh mixed is normal.
  - Music only: write "faqat musiqa".
  - If `transcript_note` says the voice wasn't heard (the speech-to-text balance), write "ovoz eshitilmadi" in the card and work from the on-screen text. Never guess the words. Tell the user once, in Batafsil, that ElevenLabs needs a top-up.
- A video you couldn't open gets no card. Name it in one line.

## 3. The card (one per video)
- **title:** `dd.mm · <views>`, linked to the post
- **meta:** `<likes> layk · <length> s`
- **1-soniya:** the on-screen text in quotes, plus what is in the frame, plus the first spoken words. Use "yozuvsiz" when there is no text and "ovoz eshitilmadi" when the voice wasn't heard.
- **Nima bor:** what happens, 1–2 sentences.
- **Olamiz** (the technique to borrow), **Olmaymiz** (why not) or **Xulosa** (for the client's own): one line.

Keep each line under ~160 characters. No adjectives the frames don't show.

## 4. The marks (the same for every video)

| Column | "ha" when |
|---|---|
| `1-soniyada yozuv` | text is on screen at 1 s (a title, a question, a subtitle of the first words) |
| `Odam kadrda` | a person is on camera (face or acting), not only hands or the car |
| `Hazil` | a skit, a joke, a meme, a game or a staged scene |
| `Narx` | the account's own price, discount or offer for its service is shown or said (a rental price per day, a bonus, "−50%"); a fuel cost or a car's market price is not this |
| `15 s gacha` | the length is 15 s or less |

Write "ha" or "yo'q". If unsure, look at the sheet again. If still unsure, leave the cell empty (the tool leaves it out).

## 5. The general conclusion: from the marks, not impressions
- Medians "with / without" a mark come only from `document_create` (or `spreadsheet_create`) `summaries` with `flags`. Quote its `computed`.
- In a chat answer without a file, give counts: "hazilli 11 videodan 8 tasi 10K dan oshgan". Never a median you worked out yourself.
- A mark seen in fewer than 3 videos is "bitta-ikkita misol", not a rule.
- Say the limit once: "N ta video, akkauntlar hajmi har xil — yo'nalish, isbot emas".
- Then **Bizga 3 qadam**. Each step is a technique with its owner (content-maker, copywriter, designer), and the first one is the one to test first.

## 6. The Word report (when a file is asked)

`document_create`, format `docx`. Order of `content`:
1. `# Xulosa`: 3–4 lines (the answer, the strongest pattern with its numbers, the first step).
2. `# Barcha videolar`: a Markdown table, one row per video.
   - Columns: Video (`[akkaunt dd.mm](link)`), Mavzu (3–5 words), Ko'rish, Uzunlik, then the 4 marks as ● / –.
   - The client's rows are marked "(biz)".
   - Sort by views, highest first.
3. `[[summary:1]]` and `[[chart:1]]`: the marks table and its chart.
4. `# Nima ko'rinadi`: 3–5 findings, each with its numbers from `computed`.
5. `# Bizga 3 qadam`, then `# Olmaymiz` (what not to copy and why).
6. `# Har video`, then `[[cards]]`.

The data and cards:
```
data: [{"name": "Raqobatchilar", "columns": ["Video", "Akkaunt", "Ko'rish", "1-soniyada yozuv", "Odam kadrda", "Hazil", "Narx", "15 s gacha"],
        "rows": [["Dgp_q", "allautorent", 598160, "yo'q", "ha", "ha", "yo'q", "ha"], …]}]
summaries: [{"title": "Belgi bor / yo'q — mediana ko'rish", "table": "Raqobatchilar",
             "flags": ["Hazil", "1-soniyada yozuv", "Odam kadrda", "15 s gacha", "Narx"],
             "metrics": [{"column": "Ko'rish", "agg": "median"}], "sort_by": "farq"}]
charts: [{"title": "Mediana ko'rish: belgi bor / yo'q", "type": "hbar", "summary": 1, "y": ["bor", "yo'q"]}]
cards: [{"group": "rentcar_grand", "group_note": "Toshkent · 32,5 ming obunachi · odatiy video 8,9 ming",
         "image": "<first_second_frame>", "title": "12.12 · 46,6 ming", "link": "https://www.instagram.com/reel/…/",
         "meta": "1 847 layk · 37 s",
         "lines": ["**1-soniya:** “Tahoe’ning to‘liq baki qanchaga tushadi?” — yigit kameraga gapiradi",
                   "**Nima bor:** i5, GLE Coupe, Tahoe — har birining to‘liq bak benzini narxi va necha km yurishi.",
                   "**Olamiz:** foydali savol + raqam: “1 kun ijara + benzin = qancha?”"]},
        {"group": "orientrentcar (biz)", "highlight": true, …}]
```

Rules for this call:
- The flags table holds only the competitors' videos, so the client's own don't blur the pattern. The client's videos are in the table of step 2 and in their own highlighted card group.
- The order of `cards` is the order of the accounts: competitors by organic views, the client's own last.
- `group_note` comes from discovery: city, followers, median views (with the window).
- `image` is the `first_second_frame` path exactly as `video_watch` returned it.

## 7. Save it for the team
Add a dated section "Videolar <sana>" to the `competitor` note:
- one line per video: date · views · link · 1-soniya · Olamiz;
- the flags table from `computed`;
- the 3 steps.

content-maker and the copywriter build on it.
