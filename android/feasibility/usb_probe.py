"""Q1: what is this USB device? Read-only: descriptors only, nothing claimed.

    termux-usb -r -E -e "python usb_probe.py" /dev/bus/usb/001/002

Run once per path that `termux-usb -l` lists. Prints the vendor and product
IDs, the product string, each interface's class and endpoints, and whether
the device is one of the FTX-1's three.
"""
from ftx1_usb import FTX1_DEVICES, USB_CLASS_NAMES, UsbDevice

usb = UsbDevice()
try:
    vid, pid = usb.vid_pid
    d = usb.desc
    print(f"{vid:04x}:{pid:04x}  {usb.string(d.iManufacturer)!r} {usb.string(d.iProduct)!r}")
    for i in usb.interfaces():
        eps = ", ".join(f"0x{a:02x}/{['ctrl', 'iso', 'bulk', 'int'][t]}/{size}"
                        for a, t, size in i["endpoints"]) or "none"
        cls = USB_CLASS_NAMES.get(i["class"], f"0x{i['class']:02x}")
        print(f"  interface {i['number']} alt {i['alt']}: {cls}; endpoints {eps}")
    role = FTX1_DEVICES.get((vid, pid))
    print(f"FTX-1 device: {role}" if role else "not an FTX-1 device")
finally:
    usb.close()
