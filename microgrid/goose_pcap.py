"""Minimal decoder for GOOSE frames in pcap or pcapng files, for capture checks.

    python -m microgrid.goose_pcap capture.pcap
"""
import struct
import sys

from .fieldio import BAYS


def tlv(data, offset):
    tag, length = data[offset], data[offset + 1]
    offset += 2
    if length & 0x80:
        count = length & 0x7F
        length = int.from_bytes(data[offset:offset + count], "big")
        offset += count
    if offset + length > len(data):
        raise ValueError("truncated element")
    return tag, data[offset:offset + length], offset + length


def elements(data):
    offset = 0
    while offset + 2 <= len(data):
        tag, value, offset = tlv(data, offset)
        yield tag, value


def value_of(tag, raw):
    if tag == 0x83:
        return raw != b"\x00"
    if tag == 0x84:                      # bit string: first octet counts unused bits
        unused, bits = raw[0], raw[1:]
        text = "".join(f"{octet:08b}" for octet in bits)
        return text[:len(text) - unused]
    return raw.hex()


def decode(frame, link=1):
    # 1 Ethernet; 113 and 276 are Linux cooked captures, without a destination address.
    if link == 276:
        kind, offset = frame[0:2], 20
    elif link in (1, 113):
        position = 12 if link == 1 else 14
        kind, offset = frame[position:position + 2], position + 2
    else:
        return None
    if kind == bytes.fromhex("8100"):              # VLAN tag
        kind, offset = frame[offset + 2:offset + 4], offset + 4
    if kind != bytes.fromhex("88b8"):
        return None
    appid, length = struct.unpack(">HH", frame[offset:offset + 4])
    tag, pdu, _ = tlv(frame[offset + 8:offset + length], 0)
    if tag != 0x61:
        return None
    fields = dict(elements(pdu))
    number = lambda t: int.from_bytes(fields[t], "big")
    return {"appid": appid, "destination": frame[:6].hex(":") if link == 1 else None, "gocb": fields[0x80].decode(),
            "ttl": number(0x81), "dataset": fields[0x82].decode(), "stNum": number(0x85),
            "sqNum": number(0x86), "confRev": number(0x88),
            "values": [value_of(t, v) for t, v in elements(fields[0xAB])]}


def packets(data):
    """Yield (link type, frame) from classic pcap or pcapng bytes."""
    magic = data[:4]
    if magic == bytes.fromhex("0a0d0d0a"):
        offset, order, links = 0, "<", []
        while offset + 12 <= len(data):
            if data[offset:offset + 4] == magic:
                order = "<" if data[offset + 8:offset + 12] == bytes.fromhex("4d3c2b1a") else ">"
                links = []
            kind, length = struct.unpack(order + "II", data[offset:offset + 8])
            if length < 12 or offset + length > len(data):
                return
            body = data[offset + 8:offset + length - 4]
            if kind == 1:                                   # interface description
                links.append(struct.unpack(order + "H", body[:2])[0])
            elif kind == 6:                                 # enhanced packet
                interface, _, _, captured = struct.unpack(order + "IIII", body[:16])
                yield links[interface], body[20:20 + captured]
            offset += length
        return
    if magic.hex() in ("d4c3b2a1", "4d3cb2a1"):
        order = "<"
    elif magic.hex() in ("a1b2c3d4", "a1b23c4d"):
        order = ">"
    else:
        raise ValueError("not a pcap or pcapng file")
    link = struct.unpack(order + "I", data[20:24])[0]
    offset = 24
    while offset + 16 <= len(data):
        size = struct.unpack(order + "I", data[offset + 8:offset + 12])[0]
        yield link, data[offset + 16:offset + 16 + size]
        offset += 16 + size


def read(path):
    with open(path, "rb") as file:
        data = file.read()
    for link, frame in packets(data):
        if len(frame) >= 16:
            message = decode(frame, link)
            if message:
                yield message


def publisher_state(message):
    """Peer dataset of a microgrid IED, in the observer's terms."""
    publisher = message["gocb"].split("LD0/")[0]
    state = {"publisher": publisher, "stNum": message["stNum"]}
    for name, value in zip(BAYS[publisher].members, message["values"][::2]):
        double = name.startswith("pos") or name == "earth"
        state[name] = int(value, 2) if double else int(value)
    return state


if __name__ == "__main__":
    for message in read(sys.argv[1]):
        print(message["gocb"], "stNum", message["stNum"], "sqNum", message["sqNum"], message["values"])
