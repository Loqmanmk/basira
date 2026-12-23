# Connect an Android phone

The phone sends its camera images to the laptop over the Wi-Fi. Chrome allows the camera only on a secure page, so the phone must first trust a certificate made by this laptop.

**This is a prototype. Do the first tests sitting at home. It does not replace a white cane, a guide dog or a sighted guide.**

## 1. Prepare the laptop (once)

1. Plug in the original charger. On battery the AI is about twice as slow.
2. Connect to a Wi-Fi that you own, and mark it as private: **Paramètres > Réseau et Internet > Wi-Fi > Propriétés > Réseau privé**. Do not do this on a public Wi-Fi.
3. Build the app and make the certificate:

```bash
npm --prefix frontend run build
uv run --project backend basira certificate
```

The last command writes three files in the `certificates` folder, which Git ignores:

| File | Use |
|---|---|
| `basira-phone.crt` | **The only one to copy to the phone.** It holds no secret. |
| `laptop.pem` | The certificate of the laptop |
| `laptop-key.pem` | Its private key. **It never leaves the laptop.** |

The certificate works for one address of the laptop, for 90 days. If the laptop gets another address, `basira serve --wifi` says so. Then run `basira certificate` again and install the new file on the phone.

## 2. Install the certificate on the phone (once)

1. Copy `basira-phone.crt` to the phone with a USB cable, for example into **Download**.
2. Open **Settings > Security & privacy > More security settings > Encryption & credentials > Install a certificate > CA certificate**. In French: **Paramètres > Sécurité et confidentialité > Autres paramètres de sécurité > Chiffrement et identifiants > Installer un certificat > Certificat CA**. The names change with the brand: searching for "certificat" in the settings also works.
3. Android warns that your data will not be private. This warning is for certificates from strangers. This one can only be used for the address of your laptop, because the key that could make others was never saved. Accept, then choose `basira-phone.crt`.

Android may ask you to set a screen lock first, and may show a "network may be monitored" notice as long as the certificate is installed.

## 3. Start

```bash
uv run --project backend basira serve --wifi
```

Add `--phone my-phone` when the distances of the phone are corrected, and `--demo` to show on the laptop what the AI sees.

- **Windows may ask about the firewall.** Allow **private networks only**.
- Scan the QR code with the phone camera, and open the link in **Chrome**.
- Allow the camera when Chrome asks.

The code changes at each start, so scan again after each restart. Stop with `Ctrl+C`.

## 4. Test with TalkBack

1. Turn TalkBack on: **Settings > Accessibility > TalkBack**, or hold both volume keys for 3 seconds.
2. With TalkBack, one touch reads an element and a double tap activates it.
3. With the eyes closed: start, ask for the state, and stop. The button **Arrêter l'assistance**, at the bottom, stops without holding a finger.

## If it does not work

| What you see | What to do |
|---|---|
| The page does not open at all | Check that both devices are on the same Wi-Fi, that it is marked private, and that the firewall allowed Basira on private networks. Some boxes isolate their devices, often on a "guest" Wi-Fi. |
| "Your connection is not private" | The certificate is not installed, or the laptop has a new address. Do not continue past this page: start again at step 1. |
| "Caméra refusée" | In Chrome, touch the icon left of the address, then **Permissions**, and allow the camera. |
| "Scannez le code" | The code is missing: scan the QR code again. |

## When the project is over

Remove the certificate from the phone: **Settings > Security & privacy > More security settings > Encryption & credentials > User credentials**, then choose Basira. Then delete the `certificates` folder of the laptop.

Sources: [Add and remove certificates](https://support.google.com/pixelphone/answer/2844832), Google. The steps were written from this page and are not checked on every brand.
