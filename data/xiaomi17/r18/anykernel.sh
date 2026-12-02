properties() { '
kernel.string=Nova 6.12.92 stock GKI for Xiaomi 17
do.devicecheck=1
device.name1=pudding
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=1
supported.versions=16-17
'; }

BLOCK=boot
IS_SLOT_DEVICE=1
SLOT_SELECT=active
RAMDISK_COMPRESSION=auto
PATCH_VBMETA_FLAG=0
NO_MAGISK_CHECK=1
[ ! -d /postinstall/tmp ] || { echo 'OTA postinstall is not supported' >&2; exit 1; }
. tools/ak3-core.sh
case "$SLOT" in _a|_b) ;; *) abort 'Active slot is unknown' ;; esac
[ "${BLOCK##*/}" = "boot$SLOT" ] || abort 'Unexpected boot partition'
split_boot
flash_boot
