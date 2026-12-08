import ipaddress

from nac_validate import RuleBase


class Rule(RuleBase):
    id = "203"
    description = "VLAN subnets are private and do not overlap across sites, and each appliance IP is a host in its subnet"
    severity = "HIGH"

    @classmethod
    def match(cls, data):
        results = []
        seen = []  # (network, vlan_id, ip_network)
        for d in (data.get("meraki") or {}).get("domains") or []:
            for o in d.get("organizations") or []:
                for n in o.get("networks") or []:
                    name = n.get("name")
                    for v in (n.get("appliance") or {}).get("vlans") or []:
                        vid = v.get("vlan_id")
                        where = f"networks[name={name}].appliance.vlans[vlan_id={vid}]"
                        if not v.get("subnet"):
                            continue
                        try:
                            net = ipaddress.ip_network(str(v["subnet"]), strict=True)
                        except ValueError as e:
                            results.append(f"{where}.subnet - {v['subnet']!r} is not a network address ({e})")
                            continue
                        if not net.is_private:
                            results.append(f"{where}.subnet - {net} is not a private range")
                        for other_name, other_vid, other in seen:
                            if net.overlaps(other):
                                results.append(f"{where}.subnet - {net} overlaps {other} ({other_name} VLAN {other_vid})")
                        seen.append((name, vid, net))
                        gw = v.get("appliance_ip")
                        if gw is not None:
                            try:
                                ip = ipaddress.ip_address(str(gw))
                            except ValueError:
                                results.append(f"{where}.appliance_ip - {gw!r} is not an IP address")
                                continue
                            if ip not in net or ip in (net.network_address, net.broadcast_address):
                                results.append(f"{where}.appliance_ip - {ip} is not a host address in {net}")
        return results
