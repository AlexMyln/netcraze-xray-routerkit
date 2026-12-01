"""Synthetic JSON only; credentials are constructed, never production exports."""
import json
import uuid


def outbound(*, tag="Example", host="node.example", port=443, shape="vnext",
             network="tcp", security="reality", flow="xtls-rprx-vision",
             user_id=None, key_character="A", short_id="00"):
    user = {"id": user_id or str(uuid.uuid4()), "encryption": "none"}
    if flow:
        user["flow"] = flow
    settings = dict(user, address=host, port=port) if shape == "flat" else {
        "vnext": [{"address": host, "port": port, "users": [user]}]}
    stream = {"network": network, "security": security}
    if security == "reality":
        stream["realitySettings"] = {"serverName": host, "fingerprint": "chrome",
            "publicKey": key_character * 43, "shortId": short_id, "spiderX": "/"}
    elif security == "tls":
        stream["tlsSettings"] = {"serverName": host, "fingerprint": "chrome", "alpn": ["h2"]}
    return {"tag": tag, "protocol": "vless", "settings": settings, "streamSettings": stream}


def subscription(*payloads):
    return json.dumps([json.loads(p) if isinstance(p, str) else p for p in payloads])
