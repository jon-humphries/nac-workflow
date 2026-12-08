import re

from nac_validate import RuleBase

VLANS = {10: "Data", 20: "Voice", 30: "Guest"}
SSID_NAME = re.compile(r"^[A-Z]{3}[0-9]{2}-(Corp|Guest)$")


class Rule(RuleBase):
    id = "202"
    description = "Every branch network follows the standard branch profile (VLANs 10/20/30, corporate and guest SSIDs)"
    severity = "HIGH"

    @classmethod
    def match(cls, data):
        results = []
        for d in (data.get("meraki") or {}).get("domains") or []:
            for o in d.get("organizations") or []:
                for n in o.get("networks") or []:
                    name = n.get("name")
                    where = f"networks[name={name}]"
                    if "nac" not in (n.get("tags") or []):
                        results.append(f"{where}.tags - must include 'nac' (marks networks managed from this repo)")

                    vlans = {}
                    for v in (n.get("appliance") or {}).get("vlans") or []:
                        try:
                            vlans[int(v.get("vlan_id"))] = v
                        except (TypeError, ValueError):
                            pass
                    for vid, vname in VLANS.items():
                        if vid not in vlans:
                            results.append(f"{where}.appliance.vlans - VLAN {vid} ({vname}) is missing")
                        elif vlans[vid].get("name") != vname:
                            results.append(f"{where}.appliance.vlans[vlan_id={vid}].name - must be {vname!r}")
                        elif vlans[vid].get("dhcp_handling") != "Run a DHCP server":
                            results.append(f"{where}.appliance.vlans[vlan_id={vid}].dhcp_handling - must be 'Run a DHCP server'")

                    ssids = {str(s.get("ssid_number")): s for s in (n.get("wireless") or {}).get("ssids") or []}
                    corp, guest = ssids.get("0"), ssids.get("1")
                    if not corp:
                        results.append(f"{where}.wireless.ssids - SSID 0 (corporate) is missing")
                    else:
                        if corp.get("auth_mode") != "psk" or not str(corp.get("wpa_encryption_mode", "")).startswith(("WPA2", "WPA3")):
                            results.append(f"{where}.wireless.ssids[ssid_number=0] - corporate SSID must use psk with WPA2 or WPA3")
                        if str(corp.get("default_vlan_id")) != "10":
                            results.append(f"{where}.wireless.ssids[ssid_number=0].default_vlan_id - must be 10 (Data)")
                    if not guest:
                        results.append(f"{where}.wireless.ssids - SSID 1 (guest) is missing")
                    else:
                        if str(guest.get("default_vlan_id")) != "30":
                            results.append(f"{where}.wireless.ssids[ssid_number=1].default_vlan_id - must be 30 (Guest)")
                        if guest.get("lan_isolation") is not True:
                            results.append(f"{where}.wireless.ssids[ssid_number=1].lan_isolation - must be true")
                    for num, s in ssids.items():
                        if num in ("0", "1") and not SSID_NAME.match(str(s.get("name", ""))):
                            results.append(f"{where}.wireless.ssids[ssid_number={num}].name - {s.get('name')!r} must be <SITECODE>-Corp or <SITECODE>-Guest, e.g. LDS01-Corp")
        return results
