"""
Which asset a host found by a scan is. Pure functions: the scan results and the assets come in, matches go out.

Order: MAC first (a DHCP that changes the IP does not create duplicates), then IP — unless both sides know a
MAC and they differ (another device took that address) — then host name, only when it points to one asset.
"""

import ipaddress


def short_name(value) -> str:
    """'PC-01.example.local' -> 'pc-01': names are compared without domain and case."""
    text = str(value or "").strip().rstrip(".").casefold()
    if not text:
        return ""
    try:
        ipaddress.ip_address(text)
        return ""  # an address used as a name tells nothing
    except ValueError:
        return text.split(".")[0]


class AssetIndex:
    """Lookup tables over the assets of a board: by MAC, by IP, by short host name."""

    def __init__(self, assets):
        self.by_mac, self.by_ip, names = {}, {}, {}
        for asset in assets:
            mac = (asset.mac or "").upper()
            if mac:
                self.by_mac.setdefault(mac, asset)
            for ip in asset.ip_addresses or []:
                self.by_ip.setdefault(ip, asset)
            for name in {short_name(asset.hostname), short_name(asset.name)} - {""}:
                names.setdefault(name, []).append(asset)
        self.by_name = {name: found[0] for name, found in names.items() if len(found) == 1}

    def match(self, host: dict):
        """(asset, how) where how is 'mac', 'ip' or 'hostname'; (None, '') when nothing matches."""
        mac = (host.get("mac") or "").upper()
        if mac and mac in self.by_mac:
            return self.by_mac[mac], "mac"
        asset = self.by_ip.get(host.get("ip") or "")
        if asset is not None and not (mac and asset.mac and asset.mac.upper() != mac):
            return asset, "ip"
        name = short_name(host.get("hostname"))
        if name and name in self.by_name:
            candidate = self.by_name[name]
            if not (mac and candidate.mac and candidate.mac.upper() != mac):
                return candidate, "hostname"
        return None, ""
