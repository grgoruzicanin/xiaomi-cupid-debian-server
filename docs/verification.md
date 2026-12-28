# Verification

Version 1.0.0, kernels 7.3.11-4, -6 and -7, tested on 25 to 28 December 2026 on one Xiaomi 12
("cupid", 8/256 GB), with a USB-C fast charger and with a computer's USB port.

"Phone" means observed on the real phone, with its log as evidence. "Test" means
an automated test (`tests/`).

## Works

| Function | Evidence |
|---|---|
| Hardware check from memory, nothing written | Phone: 10 of 10 checks |
| Installation over USB, through the browser page | Phone: about 20 s; 22 s later it is on the Wi-Fi and accepts SSH without touching the phone |
| Installation over USB, from the command line | Phone, command line installer on x86-64 CachyOS |
| Building on x86-64 | Built in an Ubuntu 26.04 container; the image runs on the phone |
| Login with only a password, no SSH key | Phone: server, remote reinstallation and rescue system; a wrong password is refused |
| Refusal of other phones, partition layouts, damaged files | Test |
| Reinstallation over SSH | Phone, through the browser page: 53 s with the restart; `/home`, `/srv` and SSH identity kept |
| Interrupted upload | Phone: running system unchanged, partial file removed |
| Update that does not start | Phone: three starts cut short, previous image restored on the fourth |
| Update that starts but whose SSH is broken | Phone: noticed, previous system back after the deadline (120 s for the test, default 600 s) |
| Rollback, back and forth | Phone |
| Power fails and returns within 60 s | Phone: 38 s on battery, countdown cancelled |
| Power fails for longer | Phone: safe shutdown after 62 s, starts by itself when power returns |
| Power returns during the shutdown | Phone: restarted by itself |
| Emergency shutdown on an empty battery | Phone: shut down, stayed off, started by itself when charged |
| Started on battery | Phone: 3 minutes on battery, no countdown |
| Off with the power button | Phone: stays off after unplugging and plugging in; button starts it |
| Heat shutdown | Phone, with the limit lowered to 60 °C: shutdown, cooling in off mode, start by itself |
| Throttling | Phone: full load settles at 79 to 80 °C |
| Battery held between thresholds | Phone: 22 mA average while holding |
| Slow charging | Phone: 532 mA on average at a setting of 500 mA, briefly up to 740 mA; none above 40 °C |
| Processor clocks | Phone: every step measured with a counted loop, up to 1786, 2496 and 2842 MHz; no wrong results under changing load. The second-highest step of the two faster groups runs at their highest clock |
| Kernel crash | Phone: restarts by itself, reachable again after 33 s |
| Frozen kernel | Phone: hardware watchdog restarts it, reachable again within a minute |
| Display, brightness, buttons, maintenance mode | Phone, also the display timeout |
| Maintenance mode by itself after 5 minutes without network | Phone |
| Rescue system with SSH login over USB | Phone: with a key and with the password; started with the volume buttons, also when pressed about a second late; disk opened, files read |
| Wi-Fi | Phone: 5 GHz, about 630 Mbit/s |
| Ethernet fails, Wi-Fi takes over, and back | Phone: 0 of 136 pings lost with the adapter switched off and on in software. Cable pulled: changes over and back, about 6.5 s interruption without `ignore_routes_with_linkdown`, which is new and not yet measured here |
| Mobile data | Phone: Telemach (Croatia) SIM without PIN, 4G/5G; reconnects after a restart. ModemManager crashed once on a manual reconnect and recovered by itself in 30 s |
| Wi-Fi fails, mobile data takes over, and back | Phone: 1 of 271 pings lost with Wi-Fi switched off and on in software |
| USB-C dock with its power supply | Phone: a powered Dell WD19TB charged it while a flash drive on the front USB-A port was detected and an Ethernet adapter was in use |
| Restart with the dock connected | Phone: Ethernet adapter and flash drive work again without replugging |
| Restart on a computer's USB port | Phone: reachable again after 34 s; maintenance network works |
| USB Ethernet adapter | Phone: UGREEN ASIX AX88179A on the rear Thunderbolt port of the dock: connected by DHCP, reached the internet, took priority over Wi-Fi |
| USB drives | Phone: detected (Verbatim flash drive) and mounted while charging |
| Bluetooth | Phone: BLE data transfer, tethering after a restart without re-pairing, stereo playback and reception plus headset microphone with PulseAudio |
| Hardware video decoding | Phone: H.264, HEVC and VP9 identical to software. VP9 needs kernel 7.3.11-7, tested as a module on 7.3.11-6 |
| Hardware video encoding | Phone: H.264 and HEVC; four 1080p jobs in parallel |
| 10-bit and 4K video, resolution changes | Phone: identical to software decoding; 10 bit and resolution changes with GStreamer. Resolution changes need kernel 7.3.11-7, tested as a module on 7.3.11-6 |
| Docker | Phone: containers with limits, port forwarding, access from the network; removed again |
| Diagnostics report | Phone: 30 of 30 checks; searched for passwords, keys, addresses and names |
| Start time, memory, storage | Phone: about 20 s to start, about 600 MB in use; the clock is right |

## Does not work

- **No real battery bypass.** The charger only accepts an input current limit; the
  software uses it to keep the battery current near zero.
- **The bootloader does not count failed starts** (counter unchanged after three).
  A kernel that cannot start at all has to be replaced over USB.
