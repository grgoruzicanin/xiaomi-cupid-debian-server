# Verification

Version 1.0.0, kernel 7.3.11-4 and 7.3.11-6, tested on 25 and 26 December 2026 on one Xiaomi 12
("cupid", 8/256 GB), with a USB-C fast charger and with a computer's USB port.

"Phone" means observed on the real phone, with its log as evidence. "Test" means
an automated test (`tests/`). Everything else is listed under "Not tested".

## Works

| Function | Evidence |
|---|---|
| Hardware check from memory, nothing written | Phone: 10 of 10 checks |
| Installation over USB, through the browser page | Phone: about 20 s; 22 s later it is on the Wi-Fi and accepts SSH without touching the phone |
| Installation over USB from a Linux computer | Phone, command line installer on x86-64 CachyOS |
| Building on x86-64 | Built in an Ubuntu 26.04 container; the image runs on the phone |
| Login with only a password, no SSH key | Phone: server, remote reinstallation and rescue system; a wrong password is refused |
| Refusal of other phones, partition layouts, damaged files | Test |
| Reinstallation over SSH and Wi-Fi | Phone, through the browser page: 53 s with the restart; `/home`, `/srv` and SSH identity kept |
| Interrupted upload | Phone: running system unchanged, partial file removed |
| Update that does not start | Phone: three starts cut short, previous image restored on the fourth |
| Update that starts but whose SSH is broken | Phone: noticed, previous system back after the deadline (120 s for the test, default 600 s) |
| Rollback, back and forth | Phone |
| Power fails and returns within 60 s | Phone: 38 s on battery, countdown cancelled |
| Power fails for longer | Phone: safe shutdown after 62 s, starts by itself when power returns |
| Power returns during the shutdown | Phone: restarted by itself |
| Emergency shutdown on an empty battery | Phone: shut down, stayed off, started by itself when charged |
| Off with the power button | Phone: stays off after unplugging and plugging in; button starts it |
| Heat shutdown | Phone, with the limit lowered to 60 °C: shutdown, cooling in off mode, start by itself |
| Throttling | Phone: full load settles at 79 to 80 °C |
| Battery held between thresholds | Phone: 22 mA average while holding |
| Slow charging | Phone: 532 mA on average at a setting of 500 mA, briefly up to 740 mA; none above 40 °C |
| Frozen kernel | Phone: hardware watchdog restarts it, reachable again within a minute |
| Display, brightness, timeout, buttons, maintenance mode | Phone |
| Maintenance mode by itself after 5 minutes without network | Phone |
| Rescue system with SSH login over USB | Phone: with a key and with the password; started with the volume buttons; disk opened, files read |
| Wi-Fi | Phone: 5 GHz, about 630 Mbit/s |
| USB-C dock and Ethernet | Phone: charged through a powered Dell WD19TB while detecting a Verbatim flash drive on the front USB-A port and reaching the internet through a UGREEN ASIX AX88179A adapter on the rear Thunderbolt port. Ethernet connected by DHCP and took priority over Wi-Fi. Also mounted drives while charging and verified Wi-Fi took over when a directly connected ASIX AX88179 adapter was unplugged. |
| Bluetooth | Phone: BLE data transfer, tethering after a restart without re-pairing, stereo playback and reception plus headset microphone with PulseAudio |
| Hardware video | Phone: H.264 decoding identical to software, H.264 and HEVC encoding, four 1080p jobs in parallel |
| Docker | Phone: containers with limits, port forwarding, access from the network; removed again |
| Diagnostics report | Phone: 29 of 30 checks (no SIM); searched for passwords, keys, addresses and names |
| Clock, start time, memory | Phone: about 18 s to start, about 600 MB in use |

## Not tested

| Function | How to test |
|---|---|
| Mobile data (the modem runs; no SIM card was available) | `docs/diagnostics.html`, "SIM card" |
| VP9 and HEVC decoding, 10 bit, more than 1080p | Tried with short generated clips, open problems: ffmpeg aborts on H.264 1080p with B-frames and a keyframe interval of 250, and does not start on 10 bit. VP9 gets a junk first frame in ffmpeg and loses it in GStreamer. HEVC, 4K H.264 and 10-bit HEVC (GStreamer) matched software decoding. |

## Does not work

- **The bootloader does not count failed starts** (counter unchanged after three).
  A kernel that cannot start at all has to be replaced over USB.
- **The charge in percent can jump.** The tested phone's battery is aged (932 cycles,
  62 % health); after a cold night switched off it showed 30 % instead of 50 % at the same voltage.
- **No real battery bypass.** The charger only accepts an input current limit; the
  software uses it to keep the battery current near zero.
- More in `docs/limits.html`.
