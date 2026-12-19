# Realism layers — so an AI image or video frame looks real

Every prompt is built from these 8 layers. **Fill every layer:** the model fills an empty layer with its own "average" variant — and exactly that averageness makes the frame look artificial.

(The idea of the method: the Claude "photoreal-director" approach shown in @shahlo.alikhanova's Reels — layers, "physics, not result words", light and shadow agreeing. The text and the word lists are ours.)

## 1. Capture story
**How** the frame was taken: who, with what, at which moment. The other layers follow it (camera, light, colour, composition) — they must not contradict it.
- "candid phone photo taken by a friend, mid-sentence, not posed"
- "frame grabbed between two takes, subject not ready yet"
- "documentary shot by a colleague during a real meeting"
- "selfie video held at arm's length, walking"

## 2. Camera and lens
| Focal length | Effect | When |
|---|---|---|
| 24-28 mm (phone) | everything in context, slight distortion at the edges | UGC, selfies, a car, a kitchen, a small room |
| 35 mm | both the person and the place read | lifestyle, "a day in my life", street, office |
| 50 mm | close to the human eye, neutral | talking to camera, testimonials |
| 85 mm | the background softens, the person separates | portrait, close-up, emotion |
Also: camera height (eye level / slightly above / low angle), how it is held (handheld, tripod, gimbal), where the focus is, movement (for video).

## 3. Light — physics, not result words
Don't write "beautiful / cinematic / professional lighting" — they describe nothing. Structure: **[source] [from which side], [quality], [what it does to the face/object]**.
- window: "soft daylight from a large window on the left, wrapping the cheek, falling into gentle shadow on the right" — intimate, UGC;
- golden hour: "low warm sun behind the right shoulder, thin rim of light on the hair, long soft shadow on the ground" — dreamy, warm;
- midday sun: "hard midday sun from above, crisp short shadows, slight sheen on the forehead" — energy, street;
- phone flash: "on-camera phone flash at night, flat frontal light, hard shadow on the wall behind" — the "this is a real photo" feeling;
- mixed: "warm desk lamp above, cool blue evening light from the window, both colours meeting on the face" — a real interior.
**Rule:** the shadow must match where the light comes from (in the composition layer too). Light and shadow that don't agree are an AI tell viewers always sense, even if they can't name it.

## 4. Skin and material texture
Skin: "visible pores on the nose and cheeks", "fine vellus hair on the jawline", "slight natural shine on the forehead", "uneven skin tone around the eyes". Hair: "a few flyaway hairs catching the light". Materials: the folds and weave of fabric, scratches on metal, a crease in paper, wear marks on a desk.

## 5. Imperfection "budget"
A real photo always has small flaws — add 2-4 on purpose:
- a slightly crooked frame, the horizon tilted 1-2°; something cut off at the edge of the frame;
- slight motion blur on a hand or hair; focus a little in front;
- a random object in the background (a cable, a mug, a person walking past);
- phone-camera noise in low light.
Too many — a broken photo; none at all — a "too perfect" AI image.

## 6. Colour and grading
A real camera look: "natural colours, slightly muted, true-to-life skin tones", "iPhone-style processing", "no heavy colour grade". If brand colours are needed — on clothes, walls, objects (with hex), don't tint the whole frame. Don't push saturation in street / natural shots.

## 7. Composition and asymmetry
The person slightly off centre; hands in a natural position (in a pocket, holding something); the head slightly turned; background details asymmetric. For a poster — clear empty space for the text ("upper third empty, plain wall"). The shadow direction matches layer 3.

## 8. Constraints — as affirmative sentences
A model sometimes reads "no ..." the opposite way. First write what you **want**, then a short negative list:
- instead of "plastic skin" → "natural skin texture with visible pores";
- instead of "no cartoon look" → "realistic photograph, true-to-life proportions";
- instead of "no extra fingers" → "hands with five fingers, natural pose, partly in pocket".
At the end a short `Negative:` (no text, no logos, no watermark, no distorted hands/faces) — if the generator supports it.

## AI tells — checklist
Check the generated result (and the prompt):
- skin too smooth, waxy; eyes too glossy or symmetric;
- strange hands and fingers; identical teeth;
- light and shadow don't agree; several suns;
- a background too clean or with a repeating pattern; meaningless lettering;
- a too "perfect" composition, everything centred;
- clothes or objects change from shot to shot (video).
If you find a tell — write that layer more precisely and generate again.

## Character consistency (reference)
With a real person (with their consent): crop the **face** (frontal, sharp) and the **full body** (with clothes) from the photo separately and upload both as references. In the prompt: "same person as the reference images: face from reference 1, outfit and body from reference 2". Write the clothes precisely in the card and repeat them in every shot.
