"""Hardware identity and installation limits for this repository's one target."""

MODEL = "Xiaomi 12"
PRODUCT = "cupid"
COMPATIBLE = f"xiaomi,{PRODUCT}"
SOC = "sm8450"
SOC_ID = 457
DTB = f"qcom/{SOC}-xiaomi-{PRODUCT}.dtb"
FIRMWARE_DIR = f"qcom/{SOC}/{PRODUCT}"

GPT_BLOCK_SIZE = 4096
BOOT_SIZE = 192 << 20
REQUIRES = {
    "product": [PRODUCT], "soc_id": SOC_ID,
    "partitions": {"boot_a": BOOT_SIZE, "boot_b": BOOT_SIZE,
                   "vbmeta_a": 128 << 10, "vbmeta_b": 128 << 10,
                   "vendor_boot_a": 96 << 20, "vendor_boot_b": 96 << 20,
                   "dtbo_a": 24 << 20, "dtbo_b": 24 << 20},
    "min_userdata": 100 << 30,
}
