# Threat model of the live server

Date: 2026-12-19, phase 6. The server runs on the laptop. The phone sends camera images over the local Wi-Fi, and the laptop answers with alerts.

**What we protect:** the camera video, which shows the street, the people in it and where the person walks. Also the person's safety: an attacker must not be able to stop the alerts silently or send false ones.

## Threats and protections

| Threat | Protection | Proof |
|---|---|---|
| A stranger on the same Wi-Fi connects | A pairing code of 256 random bits, shown as a QR code on the laptop only when a phone must be paired. It is compared in constant time. The home Wi-Fi and the hotspot have different codes. | `test_a_wrong_code_is_refused`, `test_the_phone_scans_once_then_connects_without_a_code`, `test_preparing_the_hotspot_does_not_break_the_phone_at_home` |
| The code leaks in logs or links | The code is after `#` in the address, a part that browsers never send to a server. It then travels in the first WebSocket message, never in a query string. It is never logged. | `test_the_code_never_appears_in_the_logs` |
| Someone reads the video on the network | Without `--wifi` or `--hotspot`, the server listens only on the laptop itself. With it, HTTPS and secure WebSockets are required, and the server listens on the address of that network only, not on the virtual networks of WSL or VMware. | `test_the_hotspot_is_encrypted_and_open_on_that_network_only`, `test_without_https_only_this_laptop_can_connect`, `test_the_phone_protocol_works_over_real_encryption`, `test_a_client_that_does_not_trust_the_certificate_is_stopped` |
| Another website, open on the phone, uses the socket | The `Origin` header must equal the address of the Basira page exactly. | `test_another_website_cannot_open_the_socket`, `test_another_website_is_refused_even_over_https` |
| A huge or malicious image | Size checked before anything else, then the JPEG signature, then the dimensions from the header. Full decoding comes last. | `TestLimits`, `test_damaged_jpegs_only_give_an_image_or_a_clean_refusal` (500 damaged files) |
| The server is flooded | One phone at a time, 4 connections waiting for their code, 15 messages per second, a message size limit in the server itself, closing after 5 s without code or 10 s of silence | `test_a_flood_of_messages_closes_the_session`, `test_a_second_phone_is_refused_while_the_first_works`, `test_a_silent_phone_is_disconnected` |
| A private image is saved by accident | Images stay in memory. Nothing writes them. | `test_no_image_is_ever_written_to_disk` |
| The AI stops and the phone does not know | Any model error closes the session with a reason. The phone says that assistance is paused within 1.5 s of silence, or 3 s without an answer to its images, and gives the reason when the laptop sends one. | `test_a_failing_model_closes_the_session_so_the_phone_can_say_it`, `heartbeats do not hide an AI that no longer answers the images` |
| The camera stops and the phone sends an old image | Only a live camera gives images. Otherwise the phone says that the camera stopped. | `a camera stopped by the phone`, `a camera that stops is said, with what to do` |
| An infected model file | Only files listed with their SHA-256 are loaded, with the safe loading of Ultralytics, or in `safetensors` format. | `test_check_refuses_a_changed_file`, `test_ultralytics_is_offline_and_loads_safely` |
| A library sends data away | Ultralytics and Hugging Face are set offline, without telemetry, before they are imported. No network connection was seen during analysis and training. | `test_ultralytics_is_offline_and_loads_safely`, `test_hugging_face_is_offline_and_sends_nothing` |
| A page that runs someone else's code | The laptop serves the phone app itself, with a strict Content Security Policy: only its own scripts, styles and fonts, no inline script, no other website, no framing. Only the camera is allowed, and the page is never cached. | `test_every_answer_carries_the_browser_protections`, `test_files_outside_the_page_folder_are_never_served` |
| A message from the laptop is changed or broken | The phone validates every message against a strict schema. An invalid one ends the connection, and the phone says that assistance is paused. | `tests/protocol.test.ts`, `an invalid message ends the connection` |
| A vulnerable dependency | Lock files, Dependabot, `pip-audit` and `npm audit` in CI | CI |
| A secret pushed to GitHub | `gitleaks` before each commit and in CI, on the whole history | CI |

## Found while building

- **Ultralytics replaces `PIL.Image.open` for the whole program.** On a file it does not recognise, it tries to install a package. Basira blocks the install, but the replaced function then raised an unexpected error. The server now checks the JPEG signature itself and calls Pillow's JPEG reader directly.
- **On Windows, `time.monotonic` moves in steps of about 15 ms.** The server clock uses `perf_counter`, which is also monotonic.

## Not protected, or not yet

- **Anyone who sees the laptop screen can pair** while the QR code is shown. Show it only to the phone.
- **The phone keeps the pairing code, so it is scanned only once.** This is a choice for ease of use: the code no longer changes at each start. Someone who copied it, or who holds the unlocked phone, can connect from the same Wi-Fi when the phone is not connected. The laptop shows it only the first time or with `--pair`, never logs it, and keeps it in `certificates`, which Git ignores. `basira forget-phone`, then a restart, cancels it, for the home Wi-Fi and the hotspot together.
- **The app keeps a copy of its own files on the phone,** to open when the laptop is off. No camera image and no code is in this copy (`the pairing code is never written in the kept files`).
- **The address with the code stays in the history for a moment.** The app removes it from the address bar as soon as it reads it (`is read from the part after #, then removed`). Checked in a browser: after loading, the address is only `/`.
- **The phone trusts a certificate authority made by the laptop.** Its private key signs one certificate, for one address and 90 days, and is never saved (`test_only_the_server_key_is_written`). The key of the laptop itself stays in `certificates`, without a password: someone who copies it could pretend to be the laptop, on that address only. Remove the authority from the phone at the end of the project.
- **Pillow has a known bug without a fix (CVE-2026-137940, checked on 2026-12-23).** A crafted TIFF image can crash a program that divides pixels with `ImageMath`. Basira does not call it, no installed library outside Pillow does, and the server accepts only JPEG. CI ignores this one alert and still stops on every other one. Remove the exception when a fixed version exists.
- **The demo window shows the street, with the faces of strangers.** It opens only with `--demo`, on the laptop only, saves nothing, and hides the last image after 1.5 s. Recording the screen is a choice of the person: blur the faces before sharing.
- **No protection against Wi-Fi jamming or a stolen laptop.** If the connection breaks, the phone says so after 1.5 s of silence, then tries again every 2 s.
- **The settings are kept in the phone's browser storage.** They hold no personal data: voice speed, vibration, and whether the welcome was heard.
- **`pip-audit` cannot check the GPU build of PyTorch**, because it is not on PyPI.
- **The hotspot of the laptop is a Wi-Fi like another.** Whoever knows its password joins the same network, so choose a long one. The pairing code and HTTPS still protect the video.
- **Partly tested with the real phone** (2026-12-23): HTTPS, pairing and the installed app work on the home Wi-Fi. The hotspot is not tested yet.
