"""USB access to the FTX-1 from Termux on Android, for the feasibility test.

Android gives an unprivileged app no `/dev/ttyUSB*`. Termux:API's
`termux-usb` asks the user for permission and hands the program an open
file descriptor for one USB device; libusb wraps that descriptor
(`libusb_wrap_sys_device`) and everything else is ordinary libusb. The
CP2105 has no kernel driver to lean on, so its UART is configured with the
same vendor control requests the Linux `cp210x` driver sends.

Nothing in this file is used by the deck. It runs on a phone, under
`termux-usb -E -e`, which passes the descriptor in `TERMUX_USB_FD`.

The pure helpers (`line_ctl`, `baud_bytes`, `parse_reply`, the command
builders) are tested off hardware in `test_feasibility.py`.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import time

# --- The FTX-1's three USB devices, as enumerated on the laptop and the Pi
# (docs/deploy_cyberdeck_instructions.md, Phase 0 step 2).
FTX1_DEVICES = {
    (0x10C4, 0xEA70): "CP2105 dual UART: CAT (interface 0, Enhanced port)",
    (0x0D8C, 0x0016): "C-Media USB audio codec: receive and transmit audio",
    (0x26AA, 0x0030): "Yaesu HRI USB I/F (ttyACM0 on Linux)",
}

# --- CP210x vendor requests (Silicon Labs AN571), interface-recipient.
CP210X_REQTYPE_OUT = 0x41
CP210X_IFC_ENABLE = 0x00
CP210X_SET_LINE_CTL = 0x03
CP210X_SET_MHS = 0x07
CP210X_SET_BAUDRATE = 0x1E

# CAT-1 is the CP2105's Enhanced port, interface 0. CAT-2, interface 1, can
# key the radio through RTS or DTR (CAT manual p. 2), so it is never opened.
CAT_INTERFACE = 0
CAT_BAUD = 38400          # factory default, CAT-1 RATE
CAT_STOP_BITS = 2         # factory default, CAT-1 CAT-3 STOP BIT; 2 also suits a radio set to 1


def line_ctl(data_bits: int = 8, parity: int = 0, stop_bits: int = CAT_STOP_BITS) -> int:
    """wValue for SET_LINE_CTL: bits 15-8 data bits, 7-4 parity, 3-0 stop (0=1, 2=2)."""
    stop_code = {1: 0, 2: 2}[stop_bits]
    return (data_bits << 8) | (parity << 4) | stop_code


def baud_bytes(baud: int) -> bytes:
    return int(baud).to_bytes(4, "little")


# Modem lines: bit 0 DTR, bit 1 RTS, bits 8-9 the write masks for each.
MHS_DROP_DTR_RTS = 0x0300


def parse_reply(raw: bytes) -> list[str]:
    """Split a CAT answer into `;`-terminated replies, dropping NULs and noise."""
    text = raw.replace(b"\x00", b"").decode("ascii", "replace")
    return [part + ";" for part in text.split(";")[:-1] if part.strip()]


def cmd_set_freq(hz: int) -> str:
    if not 30_000 <= hz <= 470_000_000:
        raise ValueError(f"frequency out of the FTX-1's range: {hz}")
    return f"FA{hz:09d};"


MODE_CODES = {"LSB": "1", "USB": "2", "CW-U": "3", "FM": "4", "AM": "5",
              "DATA-L": "8", "DATA-U": "C"}


def cmd_set_mode(mode: str) -> str:
    return f"MD0{MODE_CODES[mode]};"


# --- libusb through ctypes ---------------------------------------------------

class DeviceDescriptor(ctypes.Structure):
    _fields_ = [("bLength", ctypes.c_uint8), ("bDescriptorType", ctypes.c_uint8),
                ("bcdUSB", ctypes.c_uint16), ("bDeviceClass", ctypes.c_uint8),
                ("bDeviceSubClass", ctypes.c_uint8), ("bDeviceProtocol", ctypes.c_uint8),
                ("bMaxPacketSize0", ctypes.c_uint8), ("idVendor", ctypes.c_uint16),
                ("idProduct", ctypes.c_uint16), ("bcdDevice", ctypes.c_uint16),
                ("iManufacturer", ctypes.c_uint8), ("iProduct", ctypes.c_uint8),
                ("iSerialNumber", ctypes.c_uint8), ("bNumConfigurations", ctypes.c_uint8)]


class EndpointDescriptor(ctypes.Structure):
    _fields_ = [("bLength", ctypes.c_uint8), ("bDescriptorType", ctypes.c_uint8),
                ("bEndpointAddress", ctypes.c_uint8), ("bmAttributes", ctypes.c_uint8),
                ("wMaxPacketSize", ctypes.c_uint16), ("bInterval", ctypes.c_uint8),
                ("bRefresh", ctypes.c_uint8), ("bSynchAddress", ctypes.c_uint8),
                ("extra", ctypes.c_void_p), ("extra_length", ctypes.c_int)]


class InterfaceDescriptor(ctypes.Structure):
    _fields_ = [("bLength", ctypes.c_uint8), ("bDescriptorType", ctypes.c_uint8),
                ("bInterfaceNumber", ctypes.c_uint8), ("bAlternateSetting", ctypes.c_uint8),
                ("bNumEndpoints", ctypes.c_uint8), ("bInterfaceClass", ctypes.c_uint8),
                ("bInterfaceSubClass", ctypes.c_uint8), ("bInterfaceProtocol", ctypes.c_uint8),
                ("iInterface", ctypes.c_uint8),
                ("endpoint", ctypes.POINTER(EndpointDescriptor)),
                ("extra", ctypes.c_void_p), ("extra_length", ctypes.c_int)]


class Interface(ctypes.Structure):
    _fields_ = [("altsetting", ctypes.POINTER(InterfaceDescriptor)),
                ("num_altsetting", ctypes.c_int)]


class ConfigDescriptor(ctypes.Structure):
    _fields_ = [("bLength", ctypes.c_uint8), ("bDescriptorType", ctypes.c_uint8),
                ("wTotalLength", ctypes.c_uint16), ("bNumInterfaces", ctypes.c_uint8),
                ("bConfigurationValue", ctypes.c_uint8), ("iConfiguration", ctypes.c_uint8),
                ("bmAttributes", ctypes.c_uint8), ("MaxPower", ctypes.c_uint8),
                ("interface", ctypes.POINTER(Interface)),
                ("extra", ctypes.c_void_p), ("extra_length", ctypes.c_int)]


USB_CLASS_NAMES = {0x00: "per-interface", 0x01: "audio", 0x02: "CDC control",
                   0x03: "HID", 0x09: "hub", 0x0A: "CDC data", 0xFF: "vendor"}

LIBUSB_OPTION_NO_DEVICE_DISCOVERY = 2


def load_libusb():
    candidates = [os.path.join(os.environ.get("PREFIX", "/usr"), "lib", "libusb-1.0.so"),
                  ctypes.util.find_library("usb-1.0") or ""]
    for path in candidates:
        if path and (os.path.exists(path) or "/" not in path):
            try:
                return ctypes.CDLL(path)
            except OSError:
                continue
    raise SystemExit("libusb not found: pkg install libusb")


class UsbDevice:
    """One device, opened from the descriptor termux-usb passed in."""

    def __init__(self, fd: int | None = None):
        if fd is None:
            if "TERMUX_USB_FD" not in os.environ:
                raise SystemExit("run under: termux-usb -E -e 'python <script>' <device>")
            fd = int(os.environ["TERMUX_USB_FD"])
        self.lib = lib = load_libusb()
        lib.libusb_get_device.restype = ctypes.c_void_p
        lib.libusb_error_name.restype = ctypes.c_char_p
        # Android forbids scanning /dev/bus/usb; tell libusb not to try.
        lib.libusb_set_option(None, LIBUSB_OPTION_NO_DEVICE_DISCOVERY)
        self.ctx = ctypes.c_void_p()
        self._check(lib.libusb_init(ctypes.byref(self.ctx)), "libusb_init")
        self.handle = ctypes.c_void_p()
        self._check(lib.libusb_wrap_sys_device(self.ctx, ctypes.c_ssize_t(fd),
                                               ctypes.byref(self.handle)),
                    "libusb_wrap_sys_device")
        self.dev = ctypes.c_void_p(lib.libusb_get_device(self.handle))
        self.desc = DeviceDescriptor()
        self._check(lib.libusb_get_device_descriptor(self.dev, ctypes.byref(self.desc)),
                    "get_device_descriptor")
        self.claimed: list[int] = []

    def _check(self, rc: int, what: str) -> int:
        if rc < 0:
            raise OSError(f"{what}: {self.lib.libusb_error_name(rc).decode()}")
        return rc

    @property
    def vid_pid(self) -> tuple[int, int]:
        return self.desc.idVendor, self.desc.idProduct

    def string(self, index: int) -> str:
        if not index:
            return ""
        buf = ctypes.create_string_buffer(256)
        n = self.lib.libusb_get_string_descriptor_ascii(self.handle, index, buf, 256)
        return buf.value.decode("ascii", "replace") if n > 0 else ""

    def interfaces(self) -> list[dict]:
        cfg = ctypes.POINTER(ConfigDescriptor)()
        self._check(self.lib.libusb_get_active_config_descriptor(self.dev, ctypes.byref(cfg)),
                    "get_active_config_descriptor")
        out = []
        try:
            for i in range(cfg.contents.bNumInterfaces):
                iface = cfg.contents.interface[i]
                for a in range(iface.num_altsetting):
                    alt = iface.altsetting[a]
                    eps = [(alt.endpoint[e].bEndpointAddress, alt.endpoint[e].bmAttributes & 3,
                            alt.endpoint[e].wMaxPacketSize) for e in range(alt.bNumEndpoints)]
                    out.append({"number": alt.bInterfaceNumber, "alt": alt.bAlternateSetting,
                                "class": alt.bInterfaceClass, "endpoints": eps})
        finally:
            self.lib.libusb_free_config_descriptor(cfg)
        return out

    def claim(self, number: int):
        lib = self.lib
        if lib.libusb_kernel_driver_active(self.handle, number) == 1:
            self._check(lib.libusb_detach_kernel_driver(self.handle, number),
                        f"detach kernel driver from interface {number}")
        self._check(lib.libusb_claim_interface(self.handle, number), f"claim interface {number}")
        self.claimed.append(number)

    def control_out(self, request: int, value: int, index: int, data: bytes = b""):
        buf = ctypes.create_string_buffer(data, len(data)) if data else None
        self._check(self.lib.libusb_control_transfer(
            self.handle, CP210X_REQTYPE_OUT, request, value, index, buf, len(data), 1000),
            f"control request 0x{request:02x}")

    def bulk_out(self, ep: int, data: bytes, timeout_ms: int = 1000):
        done = ctypes.c_int()
        buf = ctypes.create_string_buffer(data, len(data))
        self._check(self.lib.libusb_bulk_transfer(self.handle, ep, buf, len(data),
                                                  ctypes.byref(done), timeout_ms), "bulk write")

    def bulk_in(self, ep: int, size: int = 64, timeout_ms: int = 200) -> bytes:
        done = ctypes.c_int()
        buf = ctypes.create_string_buffer(size)
        rc = self.lib.libusb_bulk_transfer(self.handle, ep, buf, size, ctypes.byref(done),
                                           timeout_ms)
        if rc < 0 and rc != -7:  # -7 LIBUSB_ERROR_TIMEOUT: nothing waiting
            self._check(rc, "bulk read")
        return buf.raw[: done.value]

    def close(self):
        for n in self.claimed:
            self.lib.libusb_release_interface(self.handle, n)
        self.lib.libusb_close(self.handle)
        self.lib.libusb_exit(self.ctx)


class Cat:
    """CAT-1 on the CP2105's interface 0. Read commands unless told otherwise."""

    def __init__(self, usb: UsbDevice):
        if usb.vid_pid != (0x10C4, 0xEA70):
            raise SystemExit(f"not the CP2105: {usb.vid_pid[0]:04x}:{usb.vid_pid[1]:04x}")
        self.usb = usb
        iface = [i for i in usb.interfaces() if i["number"] == CAT_INTERFACE and i["alt"] == 0][0]
        bulk = [e for e in iface["endpoints"] if e[1] == 2]
        self.ep_in = [e[0] for e in bulk if e[0] & 0x80][0]
        self.ep_out = [e[0] for e in bulk if not e[0] & 0x80][0]
        usb.claim(CAT_INTERFACE)
        usb.control_out(CP210X_IFC_ENABLE, 1, CAT_INTERFACE)
        usb.control_out(CP210X_SET_BAUDRATE, 0, CAT_INTERFACE, baud_bytes(CAT_BAUD))
        usb.control_out(CP210X_SET_LINE_CTL, line_ctl(), CAT_INTERFACE)
        usb.control_out(CP210X_SET_MHS, MHS_DROP_DTR_RTS, CAT_INTERFACE)
        self.drain()

    def drain(self):
        while self.usb.bulk_in(self.ep_in, 64, 50):
            pass

    def query(self, command: str, timeout_s: float = 1.0) -> str:
        """Send a read command such as 'FA;' and return the first answer, or ''."""
        self.usb.bulk_out(self.ep_out, command.encode("ascii"))
        raw = b""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline and b";" not in raw:
            raw += self.usb.bulk_in(self.ep_in, 64, 100)
        replies = parse_reply(raw)
        return replies[0] if replies else ""

    def send(self, command: str):
        """A set command. Yaesu set commands answer with silence."""
        self.usb.bulk_out(self.ep_out, command.encode("ascii"))
        time.sleep(0.05)

    def close(self):
        try:
            self.usb.control_out(CP210X_IFC_ENABLE, 0, CAT_INTERFACE)
        finally:
            self.usb.close()
