# The 60-second demo video

## Before filming

- [ ] The distance setup is done, or the phone says no metres. Then say "Voiture à gauche", without a number.
- [ ] The laptop is plugged in, or its battery is full. On battery, the alerts come later.
- [ ] A sighted helper watches the traffic. Stay on the pavement, with your eyes open.
- [ ] The QR code and the link are never visible: they contain the pairing code.
- [ ] Start with the demo window: `uv run --project backend basira serve --hotspot --demo`
- [ ] Record the screen of the laptop: **Windows + Shift + R**. Record the sound of the phone with a second phone, close to it.

## The shots

| Time | Image | Sound |
|---|---|---|
| 0 to 5 s | Black screen | Only the street, then the phone: "Stop. Voiture devant." |
| 5 to 10 s | The street appears. Title: **Basira. A phone that watches the street.** | "Voici ce que Basira a vu." |
| 10 to 35 s | The demo window: boxes, distances, and the phrase | The real voice of the phone. No music over it |
| 35 to 45 s | Two halves: what the AI sees, and the person who listens. One touch: "Personne devant. Voiture à gauche." | "Il parle peu, exprès : la rue s'écoute aussi." |
| 45 to 55 s | The diagram of the README, then three results from [evaluation.md](evaluation.md) | "Sur 5 vidéos : 13 dangers sur 18 annoncés. Le reste est écrit aussi." |
| 55 to 60 s | "Prototype. Ne remplace pas une canne." and the GitHub link | Silence |

Use the newest results on the day of the video, not the ones above.

## Never

- Never show an alert that was added afterwards. If Basira misses something, keep it, or film again.
- Never show a road crossing guided by Basira.
- Never use the stock videos for this film: use only yours.

## After filming

- Blur the faces and the number plates.
- Do not put the file in Git. Upload it to YouTube or to a GitHub release, and put its link at the top of the README.
