# Native Ubuntu Home Server

## Device-specific information (replace for each phone)
| Property | Value |
|---|---|
| Device and model | Xiaomi 12 |
| Codename | cupid |
| Bootloader status | Unlocked |
| Target OS | Latest Ubuntu LTS ARM64 |

Convert the specified phone into a reliable, headless mini home server running the target OS natively from the bootloader, without Android, Termux, proot, or virtualization.

## 1. Hardware support
- Cellular networking via SIM, Wi-Fi, Bluetooth, internal storage and display must remain functional.
- Support USB-C docks with simultaneous power delivery, Ethernet, USB peripherals, external drives and SD card readers, within hardware limitations.
- Enable hardware-accelerated video encoding and decoding where supported, without unnecessary background GPU activity or preinstalled media-server software.
- Camera, audio, gyroscope and other unnecessary peripherals are not needed. Implement additional features only if useful for server operation and reasonably straightforward.
- Ensure kernel compatibility with Docker, but do not preinstall Docker.

## 2. Battery and power management
- Use the battery exclusively as a built-in UPS, prioritizing battery longevity.
- Maintain charge between **50–70%**, with configurable thresholds.
- Run directly from external USB-C power whenever connected, within hardware limitations. Avoid deliberately discharging the battery after reaching the upper threshold; recharge only when necessary.
- Prioritize slow, configurable battery charging for UPS operation, without limiting the external power available to the system or compromising battery safety.
- On external power loss, initiate a safe shutdown after a configurable delay (**default: 60 seconds**).
- Cancel pending shutdown if external power returns.
- Perform an emergency safe shutdown below a configurable battery level (**default: 10%**), regardless of the shutdown timer.
- Automatically boot when external power returns following a power-loss shutdown.
- Automatically recover from crashes, unexpected shutdowns and other unintentional outages whenever sufficient power is available.
- Remain powered off following an intentional power-button shutdown, even if external power is disconnected and reconnected.
- Implement configurable thermal protection, including thermal throttling and safe shutdown if battery, CPU or PMIC temperatures remain dangerously high. Preserve existing hardware safety mechanisms.
- Implement charging control, thermal throttling and automatic power-on within verified hardware and firmware capabilities.

## 3. Display and physical controls
- Display a clean, comfortably readable, non-interactive server-status TUI showing battery level, charging status, temperatures, CPU/RAM utilization, storage usage, network connectivity, IP addresses, uptime and other useful metrics.
- Configure physical buttons as follows:
  - **Power tap:** Toggle display on/off.
  - **Power long press:** Initiate safe shutdown.
  - **Power press while off:** Boot the system.
  - **Volume up/down:** Adjust display brightness.
  - **Hold both volume buttons:** Enter emergency maintenance mode, enable USB networking and display connection instructions.
- Automatically turn off the display after a configurable timeout (**default: 60 seconds**).
- Avoid standard fastboot button combinations where technically possible without compromising recovery.

## 4. Installation, updates and recovery
- Verify the exact device variant, SoC, bootloader unlock status, partition layout and recovery mechanism before making any persistent changes.
- Completely replace Android with a minimal Ubuntu LTS installation containing only essential packages and explicitly requested functionality.
- Provide a reproducible installation and build process from a Linux computer over USB.
- Create a single installation utility, similar to Raspberry Pi Imager, allowing preconfiguration of Wi-Fi credentials, hostname, Linux account, SSH authentication and other essential network/server settings before flashing.
- Provide a non-destructive temporary boot or hardware validation stage before permanently flashing, wherever supported.
- Verify installation artifacts using checksums, and ensure the installer refuses incompatible devices or partition layouts.
- After installation, the phone must automatically boot, connect to the configured network and accept SSH connections without requiring interaction with its display.
- Support complete reinstallation over both USB and remotely through SSH over Wi-Fi, with appropriate automatic rollback and recovery safeguards if installation fails.
- Verify whether the device uses an A/B partition layout and leverage it where appropriate for reliable updates, reinstallation and recovery. Use an appropriate alternative if A/B partitions are unavailable.
- Preserve a reliable emergency recovery and reflashing mechanism.
- Preserve essential device-specific firmware, calibration data and modem partitions necessary for hardware functionality and recovery.

## 5. Implementation requirements
- All operational settings, including charging thresholds, charging speed, shutdown delays, emergency battery level, thermal protection and display timeout, must be configurable from Linux.
- Use native Ubuntu configuration tools, interfaces and mechanisms wherever possible, while ensuring device-specific functionality is also configurable from Linux.
- Leave network self-healing, additional storage protection and management (such as limiting log growth and monitoring free space), backup and restore to standard Ubuntu software, which I will configure later. Only functionality necessary for the requested implementation should be baked into the image.
- Prioritize reliability, minimal resource consumption, battery longevity, security, unattended operation and maintainability.
- Optimize idle power consumption, performance, memory usage, temperatures and long-term stability for continuous server operation.
- Investigate device-specific kernel, firmware, modem, bootloader, charging controller and USB hardware capabilities.
- Prefer maintained mainline Linux support where practical, and pin kernel, firmware and build dependencies for reproducible builds.
- Avoid unnecessary modifications, background services, dependencies and preinstalled software.
- Provide a complete, reproducible implementation rather than just a conceptual guide.
- Clearly document any hardware or firmware limitations that prevent a requirement from being fully implemented. Do not simulate unsupported hardware functionality or compromise hardware safety to achieve it.

## 6. Diagnostics, testing and verification
- Provide a separate, read-only hardware diagnostics and testing utility that generates shareable reports for troubleshooting with other coding agents, while preserving ordinary device testing.
- Ensure diagnostic reports exclude sensitive information such as passwords, private SSH keys and authentication credentials.
- Thoroughly test all features, failure scenarios and recovery procedures in the available development environment.
- Test power-management behavior, charging thresholds, thermal protection, physical controls, networking, unattended boot, installation, reinstallation and rollback mechanisms wherever possible.
- Clearly distinguish verified software behavior from capabilities that still require physical hardware testing.
- Provide straightforward instructions for performing any remaining physical hardware tests and collecting diagnostic reports.
- Iteratively improve the implementation based on testing results, prioritizing stability and reliability over unnecessary features.

## 7. Documentation
Provide concise, polished, offline HTML guides covering:
- Installation and initial configuration.
- Building the image and installation utility from source.
- Normal operation and configuration of all implemented features.
- Battery, power and thermal management.
- Physical buttons and emergency maintenance mode.
- USB and remote SSH reinstallation.
- Updates, rollback and emergency recovery.
- Hardware diagnostics, testing and troubleshooting.
- Known limitations.

Include all steps that must be performed physically on the phone. Keep documentation clear, practical and concise, without unnecessary explanations.

## 8. Execution and deliverables
Start working on this now. Thoroughly investigate, implement, test, iterate and improve the solution. Make the best possible use of the available development environment and tools.

Deliver a complete, maintainable and reproducible implementation, including all source code, build scripts, configuration files, installation utility, diagnostics utility, installation artifacts, documentation and verification results necessary to deploy and operate the server.

**Prioritize a fully functional, reliable implementation over a quick or superficial solution. Be transparent about anything that cannot be implemented.**