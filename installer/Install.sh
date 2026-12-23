#!/bin/sh
set -eu
umask 077
cd -- "$(dirname -- "$0")"
os="$(uname -s)"
arch="$(uname -m)"
if [ "$os" = Linux ] && [ "$arch" = x86_64 ] && [ '@PLATFORM@' = linux-64 ]; then
    parent="$HOME/.local/share/BioDesk"
    digest() { sha256sum "$1" | cut -d ' ' -f 1; }
elif [ "$os" = Darwin ] && [ '@PLATFORM@' = osx-arm64 ] && { [ "$arch" = arm64 ] || [ "$(sysctl -in hw.optional.arm64)" = 1 ]; }; then
    if [ "$(sw_vers -productVersion | cut -d . -f 1)" -lt 14 ]; then
        echo "The bundled BLAST+ executables require macOS 14 or newer."
        exit 1
    fi
    parent="$HOME/Library/Application Support/BioDesk"
    digest() { shasum -a 256 "$1" | cut -d ' ' -f 1; }
else
    echo "This package requires @LABEL@. Please use the matching ZIP."
    exit 1
fi
if [ -n "${BIODESK_INSTALL_ROOT:-}" ]; then parent="$BIODESK_INSTALL_ROOT"; fi
case "$parent" in /*) ;; *) echo "Use an absolute BIODESK_INSTALL_ROOT."; exit 1 ;; esac
dest="$parent/@DIRECTORY@"
mkdir -p "$dest"
printf '%s\n' "BioDesk @VERSION@ · @LABEL@" "1/5  Checking the local files..."
check() {
    actual="$(digest "$1")"
    if [ "$actual" != "$2" ]; then
        echo "SHA-256 mismatch for $1. Extract a new copy of the package." >&2
        exit 1
    fi
}
check SHA256SUMS @SUMS@
check scripts/setup.py @SETUP@
check assets/runtime.tar.gz @RUNTIME@
if [ ! -f "$dest/.runtime-@RUNTIME@" ] || [ ! -x "$dest/runtime/bin/python3.12" ] || [ "${BIODESK_REPAIR:-0}" = 1 ]; then
    echo "2/5  Unpacking the bundled Python and local tools..."
    tar -xzf assets/runtime.tar.gz -C "$dest"
    touch "$dest/.runtime-@RUNTIME@"
else
    echo "2/5  Local runtime already present."
fi
unset PYTHONHOME PYTHONPATH
exec "$dest/runtime/bin/python3.12" -I -B -u scripts/setup.py --root "$dest" "$@"
