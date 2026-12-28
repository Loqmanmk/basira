# Basira: experience design of the phone app

Status: **version 2, built** in phase 7, then changed after the first test on the phone. The screens are drawn in `docs/ux-screens.html`.

The person who uses Basira does not see the screen. Every rule below comes from that fact. The screen exists for a sighted helper and for the demo.

## 1. Principles

1. **Ears first.** Everything important is spoken. Nothing important is only on the screen.
2. **One action.** The main screen is one button that fills it: start, or stop.
3. **Silence is a feature.** Speak only when the person must act or know.
4. **Never fail silently.** If the laptop stops answering, the phone says so within 1.5 seconds.
5. **Never say the way is safe.** Describe what is detected, or say nothing. Never "vous pouvez traverser".
6. **Calm and short.** What, then where, then how far. One phrase at a time.
7. **Seen without reading.** One disc shows the state by its shape. Colour and words repeat it, never replace it.
8. **No accident can switch off the protection.** Starting is one touch. Stopping needs a held finger.

## 2. The journey

| Step | What happens | What the phone says |
|---|---|---|
| 1 | A helper scans the QR code shown on the laptop, **once**, and adds the icon to the home screen | — |
| 2 | First visit only: the welcome and a short practice | "Bonjour. Je vous signale les dangers devant vous. Je ne remplace pas votre canne. Touchez l'écran pour entendre un exemple." Then a sample alert with its vibration, then: "Pour arrêter, gardez un doigt sur l'écran. Essayez." |
| 3 | First visit only: before the camera permission | "Basira a besoin de la caméra pour voir la rue. Les images ne sont jamais enregistrées. Touchez l'écran, puis acceptez." |
| 4 | Main screen, waiting | "Touchez l'écran pour démarrer." |
| 5 | The person taps anywhere | "Connexion." then "Assistance active." |
| 6 | Walking | The alerts, only when needed |
| 7 | One touch while walking | What is around, the nearest first: "Personne devant, 2 mètres. Voiture à gauche." With nothing: "Assistance active. Rien de détecté." (or what is wrong) |
| 8 | The person holds a finger for 1 second | A rising tone while held, then "Assistance arrêtée." |

The first tap also unlocks the voice, the sounds and the vibration: Android allows them only after a touch.

**Why stopping needs a held finger:** a touch in a pocket or from a sleeve must never switch off the protection without the person knowing. Holding for 1 second, with a rising tone and light ticks, is deliberate. Lifting the finger early cancels.

## 3. States of a session

```
idle ──tap──▶ requesting camera ──▶ connecting ──▶ active ──tap──▶ idle
                     │                   │           │  ▲
                     ▼                   ▼           ▼  │ answers again
                   error               error     reconnecting
```

| State | Screen | Spoken when entering | Button |
|---|---|---|---|
| State | Disc | Spoken and heard when entering | Touch | Hold 1 s |
|---|---|---|---|---|
| idle | empty saffron ring, "Démarrer" | "Touchez l'écran pour démarrer." | starts | — |
| requesting camera | empty ring, "Caméra…" | — | — | — |
| connecting | empty ring, "Connexion…" | "Connexion." | — | stops |
| active | full saffron disc, "Actif", last alert below | rising two notes, "Assistance active." | says the state | stops |
| reconnecting | broken coral ring, "Pause" | low double sound, "Connexion perdue. Assistance en pause." If the laptop never answered since the start (5 s): "Ordinateur introuvable. Vérifiez que Basira est lancé sur l'ordinateur. Je continue à chercher." | says the state | stops |
| error | pale square, the problem | the problem and **one** action | the action | — |

A state machine allows only these moves. For example, alerts can never be spoken while the session is not active.

**Watchdog:** in the active state, if no message arrives from the laptop for **1.5 seconds**, the phone moves to "reconnecting" at once. The same happens after **3 seconds** without an answer to its images, even if the laptop still says that it is there. It then tries again every 2 seconds. When the laptop answers again, it says "Assistance active."

## 4. Errors: one sentence, one action

| Problem | Spoken | Action |
|---|---|---|
| Camera refused | "Caméra refusée. Demandez de l'aide pour l'autoriser dans les réglages, puis touchez l'écran." | try again |
| Opened without the QR code | "Code de connexion manquant. Scannez le code affiché sur l'ordinateur." | — |
| Wrong or old code | "Code refusé. Scannez le nouveau code affiché sur l'ordinateur." | — |
| Another phone is connected | "L'assistance est déjà utilisée par un autre téléphone." | try again |
| The AI stopped on the laptop | "L'analyse s'est arrêtée sur l'ordinateur. Assistance en pause." | try again |
| Another app or a call took the camera | "La caméra s'est arrêtée. Assistance en pause. Touchez l'écran pour réessayer." | try again |
| No camera, or browser too old | "Ce téléphone ne peut pas utiliser Basira." | — |

## 5. The voice

**Phrases**, built on the phone from the codes sent by the laptop:

| Alert | Spoken |
|---|---|
| Vehicle approaching on the left | "Voiture à gauche, 4 mètres" |
| Urgent obstacle in front | "Stop. Poteau devant" |
| Stairs | "Escalier devant, 3 mètres" |
| Crosswalk | "Passage piéton devant" |
| Uncalibrated distance (laptop says so) | "Voiture à gauche": **no number** |
| Distance checked, but with a large error | "Voiture à gauche, proche" under 2 m: **no number** |

**Order, when several alerts come:**

| Level | Behaviour | Sound before the phrase | Vibration |
|---|---|---|---|
| Urgent | Stops the current phrase and speaks at once | A short high tone, **on the side of the danger** with stereo headphones | Strong: 200 ms, pause, 200 ms |
| Warning | Waits for the end of the current phrase. Only the newest one waits | None | Short: 80 ms |
| Information | Waits for the end of the current phrase, but never takes the place of a warning | None | None |

**Directional tone:** with stereo headphones, an urgent danger on the left plays its tone in the left ear, in front in both ears, on the right in the right ear. The ear turns before the words arrive. The phone's own speaker is mono, so there it is a plain tone.

**Sounds of the app**, so the state is known even before the words:

| Moment | Sound | Vibration |
|---|---|---|
| Assistance starts | two notes going up | one short pulse |
| Assistance stops | two notes going down | one short pulse |
| Connection lost | a low double sound | one long pulse |
| Connection back | two notes going up | none |

A phrase that waited more than 2 seconds is dropped: it describes the past.

**Screen readers:** when TalkBack is on, the alerts are spoken by Basira's voice only. The text on the screen is not announced again, so nothing is said twice. The buttons and settings stay fully readable by TalkBack.

## 6. Checks done by the phone itself

| Check | When | Spoken |
|---|---|---|
| Phone tilted down | Active, for more than 2 seconds | "Inclinez le téléphone vers le haut." |
| Very dark image | Active, for more than 2 seconds | "Trop sombre. Détection limitée." |
| Camera covered | Active, image almost black and uniform | "Caméra masquée." |

Each is said once, then again only after 30 seconds if it continues.

## 7. Settings

Few on purpose, behind a small "Réglages" link at the bottom of the main screen, reachable with TalkBack:

- Voice speed: lente, normale, rapide.
- Vibration: on or off.
- Listen to the welcome again.

Saved on the phone only. Nothing personal is stored.

## 8. Look

**One disc, four shapes.** A low-vision walker sees a large light shape long before any word:

| State | Shape |
|---|---|
| Ready | an empty ring |
| Working | a full disc with a soft halo |
| Paused | a broken ring |
| Problem | a square |

**Colours: night indigo and saffron**, warm and calm, chosen for this project rather than plain black and white. Measured contrast of every text pair:

| Name | Hex | Use | Contrast on night |
|---|---|---|---|
| Night | `#121738` | background | — |
| Moon | `#F7F3FF` | main text | 15.9:1 |
| Saffron | `#FFC145` | the disc when working, actions | 10.8:1 (night on saffron: 10.8:1) |
| Mist | `#B9BEE6` | hints | 9.6:1 |
| Coral | `#FF9B85` | paused | 8.5:1 |
| Rose | `#FFD2C9` | problem square, with night text | 12.7:1 |

**Type: Atkinson Hyperlegible Next**, drawn by the Braille Institute so that letters like I, l and 1 cannot be confused. Free licence (SIL OFL). Served by the laptop with the app: the phone never loads a font from the internet.

- The whole screen is the button. The word in the disc fits any width and wraps if needed.
- Works at 200% text size, in portrait and landscape.
- The only motion: the ring filling while a finger is held, and the halo of the working disc. Both stop when the phone asks for reduced motion.

## 9. Privacy and security on the phone

- The pairing code is read from the address, then **removed from the address bar** at once, so it does not stay in the history. The phone keeps it, so the person never scans again.
- Images are taken from the camera, compressed, sent, and never stored on the phone.
- Every message from the laptop is checked before use. A message that does not match the protocol ends the session with an error, never with silence.

## 10. Not in this phase

- Darija and English (the texts are prepared for other languages).
- The demo screen with boxes (phase 8).
- Installing the HTTPS certificate on the phone (phase 8).
